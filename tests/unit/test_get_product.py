def test_found(load_handler, call):
    code, body = call(load_handler("get_product"), {"pathParameters": {"id": "prod_123"}})
    assert code == 200
    assert body["title"] == "Wireless Headphones"
    assert body["price"] == 199.99  # Decimal from DynamoDB comes back as a JSON number


def test_not_found(load_handler, call):
    assert call(load_handler("get_product"), {"pathParameters": {"id": "nope"}}) == (404, {"error": "Product not found"})


def test_missing_id(load_handler, call):
    assert call(load_handler("get_product"), {"pathParameters": None})[0] == 400
    assert call(load_handler("get_product"), {})[0] == 400
