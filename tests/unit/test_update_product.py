import json


def event(product_id, body):
    return {
        "pathParameters": {"id": product_id} if product_id else None,
        "body": body if isinstance(body, str) or body is None else json.dumps(body),
    }


def test_updates_existing_product(load_handler, call):
    code, body = call(load_handler("update_product"), event("prod_123", {"price": 149.99}))
    assert code == 200
    assert body["id"] == "prod_123"
    assert body["price"] == 149.99
    assert body["name"] == "Wireless Headphones"


def test_update_is_persisted(load_handler, call):
    call(load_handler("update_product"), event("prod_123", {"price": 149.99}))
    _, body = call(load_handler("get_product"), {"pathParameters": {"id": "prod_123"}})
    assert body["price"] == 149.99


def test_unknown_product_is_404(load_handler, call):
    assert call(load_handler("update_product"), event("nope", {"price": 1}))[0] == 404


def test_missing_id_is_400(load_handler, call):
    assert call(load_handler("update_product"), event(None, {"price": 1}))[0] == 400


def test_invalid_json_is_400(load_handler, call):
    assert call(load_handler("update_product"), event("prod_123", "{not json"))[0] == 400
