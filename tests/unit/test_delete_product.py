def test_deletes_existing_product(load_handler, call):
    handler = load_handler("delete_product")
    code, body = call(handler, {"pathParameters": {"id": "prod_123"}})
    assert code == 204
    assert body is None  # 204 has no body


def test_deleted_product_is_gone(load_handler, call):
    handler = load_handler("delete_product")
    call(handler, {"pathParameters": {"id": "prod_123"}})
    assert call(handler, {"pathParameters": {"id": "prod_123"}})[0] == 404


def test_unknown_product_is_404(load_handler, call):
    assert call(load_handler("delete_product"), {"pathParameters": {"id": "nope"}})[0] == 404


def test_missing_path_parameters_is_400(load_handler, call):
    assert call(load_handler("delete_product"), {"pathParameters": None})[0] == 400
