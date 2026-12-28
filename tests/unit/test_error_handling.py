"""Unexpected failures (e.g. DynamoDB down) must become a generic 500, never a raw Lambda error."""
import json
import logging
import sys

import pytest

from tests.events import APIGatewayEvents as ev

VALID_BODY = {"title": "X", "category": "Home", "description": "d", "price": 1}

# (lambda folder, db function that we make explode, event)
CASES = [
    ("get_product", "get_product", ev.get_product("prod_123")),
    ("get_all_products", "get_all_products", ev.get_products()),
    ("get_all_products", "get_products_by_category", ev.get_products("Electronics")),
    ("create_product", "insert_product", ev.create_product(VALID_BODY)),
    ("update_product", "update_product", ev.update_product("prod_123", VALID_BODY)),
    ("delete_product", "delete_product", ev.delete_product("prod_123")),
]


@pytest.mark.parametrize("folder,target,event", CASES, ids=[f"{c[0]}:{c[1]}" for c in CASES])
def test_unexpected_error_returns_500(folder, target, event, load_handler, products_db, monkeypatch, caplog):
    handler = load_handler(folder)

    def boom(*args, **kwargs):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(sys.modules["common.products_db"], target, boom)

    with caplog.at_level(logging.ERROR):
        res = handler(event, None)

    assert res["statusCode"] == 500
    assert json.loads(res["body"]) == {"error": "Internal server error"}
    assert "secret internal detail" not in res["body"]  # nothing leaks to the client
    assert "secret internal detail" in caplog.text  # but the traceback is logged
    assert res["headers"]["Access-Control-Allow-Origin"] == "*"  # browsers can still read the error


def test_dynamodb_client_error_returns_500(load_handler, products_db, monkeypatch, events):
    from botocore.exceptions import ClientError

    def throttled(*args, **kwargs):
        raise ClientError({"Error": {"Code": "ProvisionedThroughputExceededException", "Message": "x"}}, "GetItem")

    monkeypatch.setattr(products_db.get_table(), "get_item", throttled)
    res = load_handler("get_product")(events.get_product("prod_123"), None)
    assert res["statusCode"] == 500
