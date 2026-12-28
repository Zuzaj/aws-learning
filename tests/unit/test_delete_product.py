def test_deletes_existing_product(load_handler, call, table):
    code, body = call(load_handler("delete_product"), {"pathParameters": {"id": "prod_123"}})
    assert code == 204
    assert body is None  # 204 has no body
    assert "Item" not in table.get_item(Key={"id": "prod_123"})


def test_other_products_are_untouched(load_handler, call, table):
    call(load_handler("delete_product"), {"pathParameters": {"id": "prod_123"}})
    assert table.scan()["Count"] == 2


def test_deleting_twice_is_404(load_handler, call):
    handler = load_handler("delete_product")
    call(handler, {"pathParameters": {"id": "prod_123"}})
    assert call(handler, {"pathParameters": {"id": "prod_123"}})[0] == 404


def test_unknown_product_is_404(load_handler, call):
    assert call(load_handler("delete_product"), {"pathParameters": {"id": "nope"}})[0] == 404


def test_missing_path_parameters_is_400(load_handler, call):
    assert call(load_handler("delete_product"), {"pathParameters": None})[0] == 400
