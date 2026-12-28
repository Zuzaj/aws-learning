"""Unexpected exceptions must become a generic 500, never a raw Lambda error."""
import json
import logging
import sys

import pytest

BOOM = RuntimeError("secret internal detail")


def boom(*args, **kwargs):
    raise BOOM


# (lambda folder, name inside its module that we make explode, event)
CASES = [
    ("get_product", "get_product", {"pathParameters": {"id": "prod_123"}}),
    ("get_all_products", "get_all_products", {}),
    ("create_product", "create_product", {"body": json.dumps({"name": "X"})}),
    ("update_product", "update_product", {"pathParameters": {"id": "prod_123"}, "body": "{}"}),
    ("delete_product", "delete_product", {"pathParameters": {"id": "prod_123"}}),
]


@pytest.mark.parametrize("folder,target,event", CASES, ids=[c[0] for c in CASES])
def test_unexpected_error_returns_500(folder, target, event, load_handler, monkeypatch, caplog):
    handler = load_handler(folder)
    monkeypatch.setattr(sys.modules[f"lambda_handler_{folder}"], target, boom)

    with caplog.at_level(logging.ERROR):
        res = handler(event, None)

    assert res["statusCode"] == 500
    assert json.loads(res["body"]) == {"error": "Internal server error"}
    assert "secret internal detail" not in res["body"]  # nothing leaks to the client
    assert "secret internal detail" in caplog.text  # but the traceback is logged
    assert res["headers"]["Access-Control-Allow-Origin"] == "*"  # browsers can still read the error


def test_handle_errors_passes_normal_responses_through():
    from common.responses import create_response, handle_errors

    @handle_errors
    def ok(event, context):
        return create_response(200, {"ok": True})

    assert ok({}, None)["statusCode"] == 200
