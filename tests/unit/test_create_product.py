import json
import uuid

VALID = {"title": "Mouse", "category": "Electronics", "description": "Ergonomic", "price": 25.5}


def event(body, user_arn=None):
    e = {"body": body if isinstance(body, str) or body is None else json.dumps(body)}
    if user_arn:
        e["requestContext"] = {"identity": {"userArn": user_arn}}
    return e


def test_creates_product(load_handler, call):
    code, body = call(load_handler("create_product"), event(VALID))
    assert code == 201
    uuid.UUID(body["id"])
    assert (body["title"], body["category"], body["description"], body["price"]) == (
        "Mouse", "Electronics", "Ergonomic", 25.5)
    assert body["version"] == 1


def test_created_product_is_stored_in_dynamodb(load_handler, call, table):
    _, body = call(load_handler("create_product"), event(VALID))
    assert table.get_item(Key={"id": body["id"]})["Item"]["title"] == "Mouse"


def test_created_product_is_readable_through_the_api(load_handler, call):
    _, created = call(load_handler("create_product"), event(VALID))
    code, fetched = call(load_handler("get_product"), {"pathParameters": {"id": created["id"]}})
    assert code == 200 and fetched == created


def test_each_product_gets_its_own_id(load_handler, call):
    handler = load_handler("create_product")
    assert call(handler, event(VALID))[1]["id"] != call(handler, event(VALID))[1]["id"]


def test_records_who_created_it(load_handler, call):
    _, body = call(load_handler("create_product"), event(VALID, user_arn="arn:aws:iam::1:user/admin"))
    assert body["created_by"] == body["updated_by"] == "arn:aws:iam::1:user/admin"


def test_user_defaults_to_unknown(load_handler, call):
    assert call(load_handler("create_product"), event(VALID))[1]["created_by"] == "unknown"


def test_client_supplied_id_is_rejected(load_handler, call, table):
    before = table.scan()["Count"]
    code, body = call(load_handler("create_product"), event({**VALID, "id": "prod_123"}))
    assert (code, body) == (400, {"error": "Product id is not allowed"})
    assert table.scan()["Count"] == before


def test_audit_fields_cannot_be_forged(load_handler, call):
    _, body = call(load_handler("create_product"), event({**VALID, "created_by": "root", "version": 99}))
    assert body["created_by"] == "unknown"
    assert body["version"] == 1


def test_validation_errors_are_listed_per_field(load_handler, call):
    code, body = call(load_handler("create_product"), event({"title": "", "category": "InvalidCategory", "price": -10}))
    assert code == 400
    assert body["error"].startswith("Validation failed: ")
    for field in ("title", "category", "description", "price"):
        assert field in body["error"]


def test_missing_fields_are_400(load_handler, call):
    assert call(load_handler("create_product"), event({"title": "Only a title"}))[0] == 400


def test_invalid_json_is_400(load_handler, call):
    code, body = call(load_handler("create_product"), event("{not json"))
    assert (code, body) == (400, {"error": "Invalid JSON"})


def test_empty_body_is_400_listing_required_fields(load_handler, call):
    code, body = call(load_handler("create_product"), event(None))
    assert code == 400 and "title: Field required" in body["error"]


def test_non_object_json_is_400(load_handler, call):
    assert call(load_handler("create_product"), event("[1, 2]"))[0] == 400


def test_invalid_input_stores_nothing(load_handler, call, table):
    before = table.scan()["Count"]
    call(load_handler("create_product"), event({**VALID, "price": -1}))
    assert table.scan()["Count"] == before


def test_id_collision_is_409(load_handler, call, monkeypatch):
    import sys
    handler = load_handler("create_product")  # load first, then patch its module
    monkeypatch.setattr(sys.modules["lambda_handler_create_product"].uuid, "uuid4", lambda: "prod_123")
    code, body = call(handler, event(VALID))
    assert code == 409
    assert "already exists" in body["error"]
