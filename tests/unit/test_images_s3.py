"""common.images_s3: object keys and presigned URLs (against moto's fake S3)."""
import importlib
from urllib.parse import parse_qs, urlparse

import pytest


@pytest.fixture
def images_s3(bucket):
    return importlib.import_module("common.images_s3")


# ---------- keys ----------

def test_image_key_layout_and_default_type(images_s3):
    assert images_s3.image_key("prod_123") == "products/prod_123/main.jpg"
    assert images_s3.image_key("prod_123", "side-2") == "products/prod_123/side-2.jpg"


@pytest.mark.parametrize("bad_type", ["../x", "a/b", "UPPER", "with space", "x" * 33, "dot.jpg"])
def test_image_key_rejects_types_that_could_escape_the_folder(images_s3, ValidationError, bad_type):
    with pytest.raises(ValidationError):
        images_s3.image_key("prod_123", bad_type)


@pytest.mark.parametrize("bad_id", ["", None, "a/b", "../other"])
def test_image_key_rejects_bad_product_ids(images_s3, ValidationError, bad_id):
    with pytest.raises(ValidationError):
        images_s3.image_key(bad_id)


def test_parse_image_key_is_the_inverse_of_image_key(images_s3):
    assert images_s3.parse_image_key(images_s3.image_key("prod_123", "side")) == ("prod_123", "side")


@pytest.mark.parametrize("key", [
    "products/prod_123/main.png", "products/prod_123/main.jpg.exe", "other/prod_123/main.jpg",
    "products/main.jpg", "products/a/b/main.jpg", "products/prod_123/MAIN.jpg", "",
])
def test_parse_image_key_ignores_everything_else(images_s3, key):
    assert images_s3.parse_image_key(key) is None


# ---------- upload URL ----------

def test_upload_url_is_signed_for_this_object_and_content_type(images_s3):
    result = images_s3.create_upload_url("prod_123", "side")
    url = urlparse(result["upload_url"])
    query = parse_qs(url.query)

    assert url.hostname.startswith("test-images.s3")  # virtual-host style
    assert url.path == "/products/prod_123/side.jpg"
    assert query["X-Amz-Algorithm"] == ["AWS4-HMAC-SHA256"]  # signature v4
    assert query["X-Amz-Expires"] == ["3600"]
    assert "content-type" in query["X-Amz-SignedHeaders"][0]  # the Content-Type is part of the signature
    assert result["object_key"] == "products/prod_123/side.jpg"
    assert result["headers"] == {"Content-Type": "image/jpeg"}
    assert result["expires_in"] == 3600


def test_uploading_to_the_url_stores_the_object(images_s3, bucket):
    import requests  # moto patches `requests`, so this PUT lands in the fake bucket

    result = images_s3.create_upload_url("prod_123")
    response = requests.put(result["upload_url"], data=b"jpeg-bytes", headers=result["headers"])

    assert response.status_code == 200
    assert bucket.get_object(Bucket="test-images", Key="products/prod_123/main.jpg")["Body"].read() == b"jpeg-bytes"


# ---------- download URL ----------

def test_download_url_for_an_uploaded_image(images_s3, bucket):
    bucket.put_object(Bucket="test-images", Key="products/prod_123/main.jpg", Body=b"x")

    result = images_s3.create_download_url("prod_123")
    url = urlparse(result["download_url"])

    assert url.path == "/products/prod_123/main.jpg"
    assert parse_qs(url.query)["X-Amz-Expires"] == ["3600"]
    assert result["object_key"] == "products/prod_123/main.jpg"


def test_download_url_for_a_missing_image_is_not_found(images_s3, errors):
    with pytest.raises(errors.NotFoundError, match="Image not found"):
        images_s3.create_download_url("prod_123")


def test_other_s3_errors_are_not_reported_as_not_found(images_s3, bucket):
    import boto3

    boto3.client("s3", region_name="us-east-1").delete_bucket(Bucket="test-images")  # NoSuchBucket
    from botocore.exceptions import ClientError

    with pytest.raises(ClientError):
        images_s3.create_download_url("prod_123")


def test_the_bucket_name_comes_from_the_environment(images_s3, monkeypatch):
    monkeypatch.setenv("BUCKET_NAME", "another-bucket")
    assert images_s3.get_bucket_name() == "another-bucket"
    assert "another-bucket" in images_s3.create_upload_url("prod_123")["upload_url"]
