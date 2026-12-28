#!/usr/bin/env python3
"""Create and seed the Products table in DynamoDB Local (a Docker container, no AWS account needed).

    docker run --rm -d --name ddb-local -p 8000:8000 amazon/dynamodb-local
    python scripts/local_dynamodb.py            # create the table if missing, add sample products
    python scripts/local_dynamodb.py --reset    # drop and recreate it first

The table definition mirrors the one in the CDK stack (a test checks that they stay in sync).
"""
import argparse
import sys
from decimal import Decimal

TABLE_NAME = "Products"
DEFAULT_ENDPOINT = "http://localhost:8000"  # as seen from your machine (the Lambda container uses host.docker.internal)

TABLE_DEFINITION = {
    "KeySchema": [{"AttributeName": "id", "KeyType": "HASH"}],
    "AttributeDefinitions": [
        {"AttributeName": "id", "AttributeType": "S"},
        {"AttributeName": "category", "AttributeType": "S"},
    ],
    "GlobalSecondaryIndexes": [{
        "IndexName": "category-index",
        "KeySchema": [{"AttributeName": "category", "KeyType": "HASH"}],
        "Projection": {"ProjectionType": "ALL"},
    }],
    "BillingMode": "PAY_PER_REQUEST",
}

_AUDIT = {"created_at": "2024-01-01T00:00:00+00:00", "created_by": "seed",
          "updated_at": "2024-01-01T00:00:00+00:00", "updated_by": "seed", "version": 1}

# Fixed ids so the files in events/ keep working. Categories are ones the API accepts.
SAMPLE_PRODUCTS = [
    {"id": "prod_123", "title": "Wireless Headphones", "category": "Electronics",
     "description": "High-quality wireless headphones with noise cancellation", "price": Decimal("199.99"), **_AUDIT},
    {"id": "prod_456", "title": "USB-C Cable", "category": "Electronics",
     "description": "Braided 2 m fast-charging cable", "price": Decimal("12.99"), **_AUDIT},
    {"id": "prod_789", "title": "Ceramic Mug", "category": "Home",
     "description": "Dishwasher-safe 350 ml mug", "price": Decimal("8.49"), **_AUDIT},
]


def create_table(dynamodb, *, reset=False):
    """Create the table (idempotent). With reset=True, drop an existing one first."""
    existing = dynamodb.meta.client.list_tables()["TableNames"]
    if TABLE_NAME in existing:
        if not reset:
            return dynamodb.Table(TABLE_NAME)
        old = dynamodb.Table(TABLE_NAME)
        old.delete()
        old.wait_until_not_exists()
    table = dynamodb.create_table(TableName=TABLE_NAME, **TABLE_DEFINITION)
    table.wait_until_exists()
    return table


def seed(table):
    """Insert the sample products (put_item, so re-running just resets them)."""
    for product in SAMPLE_PRODUCTS:
        table.put_item(Item=product)
    return len(SAMPLE_PRODUCTS)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    parser.add_argument("--reset", action="store_true", help="drop and recreate the table first")
    args = parser.parse_args()

    import boto3

    dynamodb = boto3.resource(
        "dynamodb", endpoint_url=args.endpoint, region_name="us-east-1",
        aws_access_key_id="local", aws_secret_access_key="local",  # never touches real AWS
    )
    try:
        table = create_table(dynamodb, reset=args.reset)
    except Exception as e:
        raise SystemExit(
            f"Could not reach DynamoDB Local at {args.endpoint}: {e}\n"
            "Start it with: docker run --rm -d --name ddb-local -p 8000:8000 amazon/dynamodb-local"
        )
    print(f"Seeded {seed(table)} products into '{TABLE_NAME}' at {args.endpoint}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
