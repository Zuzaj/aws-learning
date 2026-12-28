def test_deletes_existing_product(load_handler, call, table, events):
    code, body = call(load_handler("delete_product"), events.delete_product("prod_123"))
    assert code == 204
    assert body is None  # 204 has no body
    assert "Item" not in table.get_item(Key={"id": "prod_123"})


def test_other_products_are_untouched(load_handler, call, table, events):
    call(load_handler("delete_product"), events.delete_product("prod_123"))
    assert table.scan()["Count"] == 2


def test_deleting_twice_is_404(load_handler, call, events):
    handler = load_handler("delete_product")
    call(handler, events.delete_product("prod_123"))
    assert call(handler, events.delete_product("prod_123"))[0] == 404


def test_unknown_product_is_404(load_handler, call, events):
    assert call(load_handler("delete_product"), events.delete_product("nope"))[0] == 404


def test_missing_path_parameters_is_400(load_handler, call, events):
    assert call(load_handler("delete_product"), events.delete_product(None))[0] == 400
