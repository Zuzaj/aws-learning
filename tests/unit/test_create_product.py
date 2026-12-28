import json


def event(body):
    return {"body": body if isinstance(body, str) or body is None else json.dumps(body)}


def test_creates_product(load_handler, call):
    code, body = call(load_handler("create_product"), event({"name": "Mouse", "price": 25.0}))
    assert code == 201
    assert body["name"] == "Mouse"
    assert body["price"] == 25.0


def test_created_product_is_stored(load_handler, call, products):
    call(load_handler("create_product"), event({"name": "Mouse", "price": 25.0}))
    assert "Mouse" in [p["name"] for p in products.get_all_products()]


def test_missing_name_is_400(load_handler, call):
    code, body = call(load_handler("create_product"), event({"price": 25.0}))
    assert code == 400
    assert "name" in body["error"]


def test_invalid_json_is_400(load_handler, call):
    code, _ = call(load_handler("create_product"), event("{not json"))
    assert code == 400


def test_empty_body_is_400(load_handler, call):
    assert call(load_handler("create_product"), event(None))[0] == 400
