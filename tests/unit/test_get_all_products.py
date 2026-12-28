def ids(body):
    return {p["id"] for p in body}


def test_returns_all_products(load_handler, call, events):
    code, body = call(load_handler("get_all_products"), events.get_products())
    assert code == 200
    assert ids(body) == {"prod_123", "prod_456", "prod_789"}


def test_has_cors_headers(load_handler, events):
    res = load_handler("get_all_products")(events.get_products(), None)
    assert res["headers"]["Content-Type"] == "application/json"
    assert res["headers"]["Access-Control-Allow-Origin"] == "*"


def test_filters_by_category(load_handler, call, events):
    code, body = call(load_handler("get_all_products"), events.get_products("Electronics"))
    assert code == 200
    assert ids(body) == {"prod_123", "prod_456"}


def test_unknown_category_returns_empty_list_not_404(load_handler, events):
    res = load_handler("get_all_products")(events.get_products("Toys"), None)
    assert res["statusCode"] == 200
    assert res["body"] == "[]"


def test_no_query_string_returns_everything(load_handler, call, events):
    event = events.get_products()
    assert event["queryStringParameters"] is None  # what API Gateway sends
    assert len(call(load_handler("get_all_products"), event)[1]) == 3


def test_empty_table_returns_empty_list(load_handler, table, events):
    for item in table.scan()["Items"]:
        table.delete_item(Key={"id": item["id"]})
    res = load_handler("get_all_products")(events.get_products(), None)
    assert (res["statusCode"], res["body"]) == (200, "[]")
