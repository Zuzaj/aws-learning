def test_found(load_handler, call, events):
    code, body = call(load_handler("get_product"), events.get_product("prod_123"))
    assert code == 200
    assert body["title"] == "Wireless Headphones"
    assert body["price"] == 199.99  # Decimal from DynamoDB comes back as a JSON number


def test_not_found(load_handler, call, events):
    assert call(load_handler("get_product"), events.get_product("nope")) == (404, {"error": "Product not found"})


def test_missing_id(load_handler, call, events):
    assert call(load_handler("get_product"), events.get_product(None)) == (400, {"error": "Product id is required"})
