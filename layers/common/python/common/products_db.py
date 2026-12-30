"""All DynamoDB access for the product catalog (handlers never touch boto3 directly).

Table: partition key `id` (String), GSI `category-index` on `category`.
Item: id, title, category, description, price (Decimal), version, created_at/by, updated_at/by,
and optionally image_keys (string set of S3 object keys, added by the image-upload trigger).

Input is validated by product_schema before it gets here; this module only talks to DynamoDB.
"""
import os
import uuid
from datetime import datetime, timezone

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from common.errors import ConflictError, NotFoundError

CATEGORY_INDEX = "category-index"

_table = None


def get_table():
    """Created on first use, then reused across warm invocations."""
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(os.environ.get("TABLE_NAME", "Products"))
    return _table


# ---------- reads ----------

def get_product(product_id):
    return get_table().get_item(Key={"id": product_id}).get("Item")


def _collect(operation, **kwargs):
    """Run a scan/query to the end, following DynamoDB's 1 MB pagination."""
    items = []
    while True:
        page = operation(**kwargs)
        items.extend(page.get("Items", []))
        if "LastEvaluatedKey" not in page:
            return items
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def get_all_products():
    """Full table scan: fine for a small catalog, avoid on a hot path at scale."""
    return _collect(get_table().scan)


def get_products_by_category(category):
    """Query the category GSI (exact, case-sensitive match; eventually consistent)."""
    return _collect(
        get_table().query,
        IndexName=CATEGORY_INDEX,
        KeyConditionExpression=Key("category").eq(category),
    )


# ---------- writes ----------

def _now():
    return datetime.now(timezone.utc).isoformat()


def insert_product(item, user_arn="unknown"):
    """Store a new product (the caller supplies a generated `id`).

    put_item overwrites silently, so a condition makes it a true insert:
    a duplicate id raises ConflictError instead of replacing the existing product.
    """
    timestamp = _now()
    item = {
        **item,
        "version": 1,
        "created_at": timestamp,
        "created_by": user_arn,
        "updated_at": timestamp,
        "updated_by": user_arn,
    }
    try:
        get_table().put_item(
            Item=item,
            ConditionExpression="attribute_not_exists(#id)",
            ExpressionAttributeNames={"#id": "id"},
        )
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            raise ConflictError(f"Product with id {item['id']} already exists")
        raise
    return item


def update_product(product_id, fields, user_arn="unknown", expected_version=None):
    """Replace the given fields of an existing product and return the updated item.

    - NotFoundError if the product doesn't exist (the condition stops update_item from creating it).
    - With expected_version, ConflictError if someone changed the product since the caller read it
      (optimistic locking). Without it, the last write wins.
    - Never touches created_at / created_by; always bumps version, updated_at, updated_by.
    """
    names = {"#id": "id", "#version": "version", "#updated_at": "updated_at", "#updated_by": "updated_by"}
    values = {":now": _now(), ":user": user_arn, ":zero": 0, ":one": 1}
    sets = [
        "#updated_at = :now",
        "#updated_by = :user",
        "#version = if_not_exists(#version, :zero) + :one",  # also works for items written before versioning
    ]
    for i, (field, value) in enumerate(fields.items()):
        names[f"#f{i}"] = field  # aliases dodge DynamoDB reserved words
        values[f":f{i}"] = value
        sets.append(f"#f{i} = :f{i}")

    condition = "attribute_exists(#id)"
    if expected_version is not None:
        condition += " AND #version = :expected"
        values[":expected"] = expected_version

    try:
        response = get_table().update_item(
            Key={"id": product_id},
            UpdateExpression="SET " + ", ".join(sets),
            ConditionExpression=condition,
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
            ReturnValues="ALL_NEW",
        )
        return response["Attributes"]
    except ClientError as e:
        if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        # Two different reasons fail the same condition; look to tell them apart.
        if expected_version is not None and get_product(product_id) is not None:
            raise ConflictError("Product was modified by another user. Please refresh and try again.")
        raise NotFoundError(f"Product with id {product_id} does not exist")


def add_product_image(product_id, image_key):
    """Link an uploaded image (its S3 object key) to a product. False if there is no such product.

    `image_keys` is a string SET: adding the same key twice changes nothing, which matters
    because S3 notifications are delivered at least once (and re-uploads fire them again).
    Deliberately leaves `version` alone, so a client's optimistic-locking PUT isn't broken
    by an image landing in between.
    """
    try:
        get_table().update_item(
            Key={"id": product_id},
            UpdateExpression="ADD #keys :key",
            ConditionExpression="attribute_exists(#id)",  # never create a product just for an image
            ExpressionAttributeNames={"#id": "id", "#keys": "image_keys"},
            ExpressionAttributeValues={":key": {image_key}},
        )
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def delete_product(product_id):
    """True if deleted, False if there was no such product."""
    try:
        get_table().delete_item(
            Key={"id": product_id},
            ConditionExpression="attribute_exists(#id)",
            ExpressionAttributeNames={"#id": "id"},
        )
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise
