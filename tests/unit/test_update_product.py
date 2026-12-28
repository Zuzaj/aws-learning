from decimal import Decimal

VALID = {"title": "Better Headphones", "category": "Audio", "description": "Even quieter", "price": 149.99}


def test_updates_existing_product(load_handler, call, events):
    code, body = call(load_handler("update_product"), events.update_product("prod_123", VALID))
    assert code == 200
    assert body["id"] == "prod_123"
    assert (body["title"], body["category"], body["description"], body["price"]) == (
        "Better Headphones", "Audio", "Even quieter", 149.99)
    assert body["version"] == 2


def test_update_is_persisted(load_handler, call, events):
    call(load_handler("update_product"), events.update_product("prod_123", VALID))
    _, body = call(load_handler("get_product"), events.get_product("prod_123"))
    assert body["price"] == 149.99


def test_records_who_updated_it_and_keeps_the_creator(load_handler, call, events):
    _, body = call(load_handler("update_product"), events.update_product("prod_123", VALID, user_arn="arn:me"))
    assert body["updated_by"] == "arn:me"
    assert body["created_by"] == "seed"
    assert body["created_at"] == "2024-01-01T00:00:00+00:00"


def test_unknown_product_is_404_and_not_created(load_handler, call, table, events):
    code, body = call(load_handler("update_product"), events.update_product("nope", VALID))
    assert code == 404
    assert "nope" in body["error"]
    assert "Item" not in table.get_item(Key={"id": "nope"})


def test_missing_id_is_400(load_handler, call, events):
    assert call(load_handler("update_product"), events.update_product(None, VALID))[0] == 400


def test_invalid_json_is_400(load_handler, call, events):
    assert call(load_handler("update_product"), events.update_product("prod_123", raw_body="{not json"))[0] == 400


def test_put_is_a_full_replace_so_missing_fields_are_400(load_handler, call, events):
    code, body = call(load_handler("update_product"), events.update_product("prod_123", {"price": 149.99}))
    assert code == 400 and "title: Field required" in body["error"]


def test_invalid_field_is_400_and_changes_nothing(load_handler, call, table, events):
    event = events.update_product("prod_123", {**VALID, "price": -1})
    assert call(load_handler("update_product"), event)[0] == 400
    assert table.get_item(Key={"id": "prod_123"})["Item"]["price"] == Decimal("199.99")


def test_invalid_category_is_400(load_handler, call, events):
    code, body = call(load_handler("update_product"), events.update_product("prod_123", {**VALID, "category": "Toys"}))
    assert code == 400 and "Invalid category" in body["error"]


def test_body_cannot_change_the_id_or_audit_fields(load_handler, call, table, events):
    event = events.update_product("prod_123", {**VALID, "id": "other", "created_by": "me"})
    _, body = call(load_handler("update_product"), event)
    assert body["id"] == "prod_123" and body["created_by"] == "seed"
    assert "Item" not in table.get_item(Key={"id": "other"})


# ---------- optimistic locking ----------

def test_matching_version_succeeds_and_increments(load_handler, call, events):
    code, body = call(load_handler("update_product"), events.update_product("prod_123", {**VALID, "version": 1}))
    assert (code, body["version"]) == (200, 2)


def test_stale_version_is_409_and_changes_nothing(load_handler, call, table, events):
    handler = load_handler("update_product")
    call(handler, events.update_product("prod_123", {**VALID, "version": 1}))  # someone else got there first
    code, body = call(handler, events.update_product("prod_123", {**VALID, "title": "Mine", "version": 1}))
    assert code == 409
    assert "modified by another user" in body["error"]
    assert table.get_item(Key={"id": "prod_123"})["Item"]["title"] == "Better Headphones"


def test_clients_can_retry_after_a_conflict_with_the_fresh_version(load_handler, call, events):
    handler = load_handler("update_product")
    call(handler, events.update_product("prod_123", {**VALID, "version": 1}))
    code, body = call(handler, events.update_product("prod_123", {**VALID, "title": "Mine", "version": 2}))
    assert (code, body["title"], body["version"]) == (200, "Mine", 3)


def test_version_on_unknown_product_is_404_not_409(load_handler, call, events):
    assert call(load_handler("update_product"), events.update_product("nope", {**VALID, "version": 1}))[0] == 404


def test_invalid_version_is_400(load_handler, call, events):
    assert call(load_handler("update_product"), events.update_product("prod_123", {**VALID, "version": 0}))[0] == 400
