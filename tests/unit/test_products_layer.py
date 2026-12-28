"""Unit tests for the shared data-access functions in layers/common."""


def test_get_all_products_returns_catalog(products):
    assert {p["id"] for p in products.get_all_products()} == {"prod_123", "prod_456"}


def test_update_product_merges_fields(products):
    updated = products.update_product("prod_123", {"price": 149.99})
    assert updated["price"] == 149.99
    assert updated["name"] == "Wireless Headphones"  # untouched field kept
    assert products.get_product("prod_123")["price"] == 149.99


def test_update_product_unknown_id_returns_none(products):
    assert products.update_product("nope", {"price": 1}) is None


def test_delete_product(products):
    assert products.delete_product("prod_123") is True
    assert products.get_product("prod_123") is None


def test_delete_product_unknown_id_returns_false(products):
    assert products.delete_product("nope") is False
