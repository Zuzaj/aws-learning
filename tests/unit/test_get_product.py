import json
import os
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path.insert(0, os.path.join(ROOT, "layers", "common", "python"))
sys.path.insert(0, os.path.join(ROOT, "lambdas", "get_product"))

from lambda_function import handler  # noqa: E402


def call(event):
    res = handler(event, None)
    return res["statusCode"], json.loads(res["body"])


def test_found():
    code, body = call({"pathParameters": {"id": "prod_123"}})
    assert code == 200 and body["name"] == "Wireless Headphones"


def test_not_found():
    assert call({"pathParameters": {"id": "nope"}})[0] == 404


def test_missing_id():
    assert call({"pathParameters": None})[0] == 400
