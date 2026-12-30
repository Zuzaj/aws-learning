"""The three image Lambdas: upload URL, download URL, and the S3 trigger that links images to products."""
import importlib
from urllib.parse import urlparse


# ---------- GET /products/{id}/images/upload-url ----------

def test_upload_url_for_an_existing_product(load_handler, bucket, call, events):
    status, body = call(load_handler("get_image_upload_url"), events.get_image_upload_url("prod_123"))

    assert status == 200
    assert urlparse(body["upload_url"]).path == "/products/prod_123/main.jpg"
    assert body["object_key"] == "products/prod_123/main.jpg"
    assert body["headers"] == {"Content-Type": "image/jpeg"}
    assert body["expires_in"] == 3600


def test_upload_url_honours_the_type_query_parameter(load_handler, bucket, call, events):
    status, body = call(load_handler("get_image_upload_url"), events.get_image_upload_url("prod_123", "side"))
    assert status == 200 and body["object_key"] == "products/prod_123/side.jpg"


def test_upload_url_for_an_unknown_product_is_404(load_handler, bucket, call, events):
    status, body = call(load_handler("get_image_upload_url"), events.get_image_upload_url("nope"))
    assert (status, body) == (404, {"error": "Product not found"})


def test_upload_url_without_an_id_is_400(load_handler, bucket, call, events):
    status, body = call(load_handler("get_image_upload_url"), events.get_image_upload_url(None))
    assert (status, body) == (400, {"error": "Product id is required"})


def test_upload_url_rejects_a_dangerous_type_before_touching_the_database(load_handler, bucket, call, events):
    status, body = call(load_handler("get_image_upload_url"), events.get_image_upload_url("nope", "../../x"))
    assert status == 400 and "Image type" in body["error"]  # 400, not 404: validated first


def test_upload_url_hides_internal_errors(load_handler, bucket, call, events, monkeypatch):
    handler = load_handler("get_image_upload_url")
    monkeypatch.delenv("BUCKET_NAME")  # misconfigured function
    status, body = call(handler, events.get_image_upload_url("prod_123"))
    assert (status, body) == (500, {"error": "Internal server error"})


# ---------- GET /products/{id}/images/download-url ----------

def test_download_url_for_an_uploaded_image(load_handler, bucket, call, events):
    bucket.put_object(Bucket="test-images", Key="products/prod_123/main.jpg", Body=b"x")

    status, body = call(load_handler("get_image_download_url"), events.get_image_download_url("prod_123"))

    assert status == 200
    assert urlparse(body["download_url"]).path == "/products/prod_123/main.jpg"
    assert body["expires_in"] == 3600


def test_download_url_for_a_missing_image_is_404(load_handler, bucket, call, events):
    status, body = call(load_handler("get_image_download_url"), events.get_image_download_url("prod_123", "side"))
    assert (status, body) == (404, {"error": "Image not found"})


def test_download_url_without_an_id_is_400(load_handler, bucket, call, events):
    status, body = call(load_handler("get_image_download_url"), events.get_image_download_url(None))
    assert (status, body) == (400, {"error": "Product id is required"})


def test_download_url_rejects_a_dangerous_type(load_handler, bucket, call, events):
    status, _ = call(load_handler("get_image_download_url"), events.get_image_download_url("prod_123", "a/b"))
    assert status == 400


# ---------- S3 trigger: process_product_image ----------

def test_trigger_links_the_image_to_the_product(load_handler, table, s3_events):
    result = load_handler("process_product_image")(s3_events.object_created("products/prod_123/main.jpg"), None)

    assert result == {"linked": 1}
    assert table.get_item(Key={"id": "prod_123"})["Item"]["image_keys"] == {"products/prod_123/main.jpg"}


def test_trigger_collects_several_images_and_is_idempotent(load_handler, table, s3_events):
    handler = load_handler("process_product_image")
    event = s3_events.object_created("products/prod_123/main.jpg", "products/prod_123/side.jpg")

    handler(event, None)
    handler(event, None)  # S3 delivers at least once, and a re-upload fires it again

    assert table.get_item(Key={"id": "prod_123"})["Item"]["image_keys"] == {
        "products/prod_123/main.jpg", "products/prod_123/side.jpg"}


def test_trigger_decodes_url_encoded_keys(load_handler, table, s3_events):
    table.put_item(Item={"id": "a=b", "title": "T", "category": "Home"})

    result = load_handler("process_product_image")(s3_events.object_created("products/a=b/main.jpg"), None)

    assert result == {"linked": 1}  # S3 sent products/a%3Db/main.jpg
    assert table.get_item(Key={"id": "a=b"})["Item"]["image_keys"] == {"products/a=b/main.jpg"}


def test_trigger_does_not_create_products_for_unknown_ids(load_handler, table, s3_events):
    result = load_handler("process_product_image")(s3_events.object_created("products/ghost/main.jpg"), None)

    assert result == {"linked": 0}
    assert "Item" not in table.get_item(Key={"id": "ghost"})


def test_trigger_skips_keys_it_does_not_recognise_but_still_handles_the_rest(load_handler, table, s3_events):
    event = s3_events.object_created("products/prod_123/notes.txt", "stray/file.jpg", "products/prod_456/main.jpg")

    result = load_handler("process_product_image")(event, None)

    assert result == {"linked": 1}
    assert "image_keys" not in table.get_item(Key={"id": "prod_123"})["Item"]
    assert table.get_item(Key={"id": "prod_456"})["Item"]["image_keys"] == {"products/prod_456/main.jpg"}


def test_trigger_with_no_records_is_a_no_op(load_handler, table):
    assert load_handler("process_product_image")({}, None) == {"linked": 0}


def test_trigger_raises_on_unexpected_errors_so_lambda_retries(load_handler, table, s3_events, monkeypatch):
    handler = load_handler("process_product_image")
    monkeypatch.setattr(importlib.import_module("common.products_db"), "get_table",
                        lambda: (_ for _ in ()).throw(RuntimeError("dynamodb is down")))
    try:
        handler(s3_events.object_created("products/prod_123/main.jpg"), None)
    except RuntimeError:
        return
    raise AssertionError("an unexpected error must not be swallowed")


# ---------- images show up in the API ----------

def test_linked_images_are_returned_by_get_product_as_a_sorted_list(load_handler, table, call, events, s3_events):
    load_handler("process_product_image")(
        s3_events.object_created("products/prod_123/side.jpg", "products/prod_123/main.jpg"), None)

    status, body = call(load_handler("get_product"), events.get_product("prod_123"))

    assert status == 200
    assert body["image_keys"] == ["products/prod_123/main.jpg", "products/prod_123/side.jpg"]


def test_updating_a_product_keeps_its_images_and_linking_keeps_the_version(load_handler, table, call, events, s3_events):
    load_handler("process_product_image")(s3_events.object_created("products/prod_123/main.jpg"), None)
    assert table.get_item(Key={"id": "prod_123"})["Item"]["version"] == 1  # an image doesn't invalidate a client's copy

    status, body = call(load_handler("update_product"), events.update_product("prod_123", {
        "title": "Renamed", "category": "Electronics", "description": "d", "price": "10.00", "version": 1}))

    assert status == 200
    assert table.get_item(Key={"id": "prod_123"})["Item"]["image_keys"] == {"products/prod_123/main.jpg"}
