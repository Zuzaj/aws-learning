import uuid

VALID = {"title": "Mouse", "category": "Electronics", "description": "Ergonomic", "price": 25.5}


def test_creates_product(load_handler, call, events):
    code, body = call(load_handler("create_product"), events.create_product(VALID))
    assert code == 201
    uuid.UUID(body["id"])
    assert (body["title"], body["category"], body["description"], body["price"]) == (
        "Mouse", "Electronics", "Ergonomic", 25.5)
    assert body["version"] == 1


def test_created_product_is_stored_in_dynamodb(load_handler, call, table, events):
    _, body = call(load_handler("create_product"), events.create_product(VALID))
    assert table.get_item(Key={"id": body["id"]})["Item"]["title"] == "Mouse"


def test_created_product_is_readable_through_the_api(load_handler, call, events):
    _, created = call(load_handler("create_product"), events.create_product(VALID))
    code, fetched = call(load_handler("get_product"), events.get_product(created["id"]))
    assert code == 200 and fetched == created


def test_each_product_gets_its_own_id(load_handler, call, events):
    handler = load_handler("create_product")
    assert call(handler, events.create_product(VALID))[1]["id"] != call(handler, events.create_product(VALID))[1]["id"]


def test_records_who_created_it(load_handler, call, events):
    event = events.create_product(VALID, user_arn="arn:aws:iam::1:user/admin")
    _, body = call(load_handler("create_product"), event)
    assert body["created_by"] == body["updated_by"] == "arn:aws:iam::1:user/admin"


def test_user_defaults_to_unknown_without_iam_auth(load_handler, call, events):
    assert call(load_handler("create_product"), events.create_product(VALID))[1]["created_by"] == "unknown"


def test_client_supplied_id_is_rejected(load_handler, call, table, events):
    before = table.scan()["Count"]
    code, body = call(load_handler("create_product"), events.create_product({**VALID, "id": "prod_123"}))
    assert (code, body) == (400, {"error": "Product id is not allowed"})
    assert table.scan()["Count"] == before


def test_audit_fields_cannot_be_forged(load_handler, call, events):
    _, body = call(load_handler("create_product"), events.create_product({**VALID, "created_by": "root", "version": 99}))
    assert body["created_by"] == "unknown"
    assert body["version"] == 1


def test_validation_errors_are_listed_per_field(load_handler, call, events):
    bad = {"title": "", "category": "InvalidCategory", "price": -10}
    code, body = call(load_handler("create_product"), events.create_product(bad))
    assert code == 400
    assert body["error"].startswith("Validation failed: ")
    for field in ("title", "category", "description", "price"):
        assert field in body["error"]


def test_missing_fields_are_400(load_handler, call, events):
    assert call(load_handler("create_product"), events.create_product({"title": "Only a title"}))[0] == 400


def test_invalid_json_is_400(load_handler, call, events):
    code, body = call(load_handler("create_product"), events.create_product(raw_body="{not json"))
    assert (code, body) == (400, {"error": "Invalid JSON"})


def test_empty_body_is_400_listing_required_fields(load_handler, call, events):
    code, body = call(load_handler("create_product"), events.create_product())
    assert code == 400 and "title: Field required" in body["error"]


def test_non_object_json_is_400(load_handler, call, events):
    assert call(load_handler("create_product"), events.create_product(raw_body="[1, 2]"))[0] == 400


def test_invalid_input_stores_nothing(load_handler, call, table, events):
    before = table.scan()["Count"]
    call(load_handler("create_product"), events.create_product({**VALID, "price": -1}))
    assert table.scan()["Count"] == before


def test_id_collision_is_409(load_handler, call, monkeypatch, events):
    import sys
    handler = load_handler("create_product")  # load first, then patch its module
    monkeypatch.setattr(sys.modules["lambda_handler_create_product"].uuid, "uuid4", lambda: "prod_123")
    code, body = call(handler, events.create_product(VALID))
    assert code == 409
    assert "already exists" in body["error"]
