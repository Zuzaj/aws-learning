def test_returns_all_products(load_handler, call):
    code, body = call(load_handler("get_all_products"), {})
    assert code == 200
    assert {p["id"] for p in body} == {"prod_123", "prod_456"}


def test_has_cors_headers(load_handler):
    res = load_handler("get_all_products")({}, None)
    assert res["headers"]["Content-Type"] == "application/json"
    assert res["headers"]["Access-Control-Allow-Origin"] == "*"
