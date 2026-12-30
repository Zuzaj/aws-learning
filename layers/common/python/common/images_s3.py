"""Product images in S3: object keys and presigned URLs (handlers never touch boto3 directly).

Layout: products/<product_id>/<type>.jpg   (type: main, side, ...)

The bucket is private. Clients upload and download through presigned URLs, which are
signed with the Lambda's own permissions and expire after URL_EXPIRES_SECONDS.
"""
import os
import re

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from common.errors import NotFoundError, ValidationError

URL_EXPIRES_SECONDS = 3600
IMAGE_CONTENT_TYPE = "image/jpeg"
DEFAULT_IMAGE_TYPE = "main"

_TYPE = r"[a-z0-9_-]{1,32}"
_IMAGE_TYPE_RE = re.compile(rf"^{_TYPE}$")
_IMAGE_KEY_RE = re.compile(rf"^products/(?P<product_id>[^/]+)/(?P<image_type>{_TYPE})\.jpg$")

_client = None


def get_client():
    """Created on first use, then reused across warm invocations.

    Signature v4 + virtual-host addressing make presigned URLs use the bucket's own Region
    endpoint (required everywhere except us-east-1).
    """
    global _client
    if _client is None:
        _client = boto3.client("s3", config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))
    return _client


def get_bucket_name():
    return os.environ["BUCKET_NAME"]


# ---------- object keys ----------

def image_key(product_id, image_type=None):
    """products/<product_id>/<type>.jpg. Rejects anything that could point outside that folder."""
    image_type = image_type or DEFAULT_IMAGE_TYPE
    if not _IMAGE_TYPE_RE.match(image_type):
        raise ValidationError("Image type must be 1-32 characters: lowercase letters, digits, _ or -")
    if not product_id or "/" in product_id:
        raise ValidationError("Invalid product id")
    return f"products/{product_id}/{image_type}.jpg"


def parse_image_key(key):
    """(product_id, image_type) for a key made by image_key(), else None."""
    match = _IMAGE_KEY_RE.match(key)
    return (match["product_id"], match["image_type"]) if match else None


# ---------- presigned URLs ----------

def create_upload_url(product_id, image_type=None):
    """URL the client PUTs a JPEG to. The client must send the Content-Type that is signed into it."""
    key = image_key(product_id, image_type)
    url = get_client().generate_presigned_url(
        "put_object",
        Params={"Bucket": get_bucket_name(), "Key": key, "ContentType": IMAGE_CONTENT_TYPE},
        ExpiresIn=URL_EXPIRES_SECONDS,
    )
    return {
        "upload_url": url,
        "object_key": key,
        "headers": {"Content-Type": IMAGE_CONTENT_TYPE},
        "expires_in": URL_EXPIRES_SECONDS,
    }


def create_download_url(product_id, image_type=None):
    """URL the client GETs the image from. NotFoundError if nothing was uploaded.

    generate_presigned_url never contacts S3, so without the head_object check a URL for a
    missing image would be handed out and only fail later with a 404 from S3.
    """
    key = image_key(product_id, image_type)
    try:
        get_client().head_object(Bucket=get_bucket_name(), Key=key)
    except ClientError as e:
        if e.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
            raise NotFoundError("Image not found")
        raise
    url = get_client().generate_presigned_url(
        "get_object",
        Params={"Bucket": get_bucket_name(), "Key": key},
        ExpiresIn=URL_EXPIRES_SECONDS,
    )
    return {"download_url": url, "object_key": key, "expires_in": URL_EXPIRES_SECONDS}
