"""Shared pytest helpers.

Handler tests run against moto's in-memory DynamoDB with the same key schema and
GSI as the CDK table, so the real boto3 calls and expressions are exercised.
"""
import importlib
import importlib.util
import json
import os
import sys
from decimal import Decimal

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
LAYER_PATH = os.path.join(ROOT, "layers", "common", "python")

if LAYER_PATH not in sys.path:
    sys.path.insert(0, LAYER_PATH)

SEED = [
    {"id": "prod_123", "title": "Wireless Headphones", "category": "Electronics",
     "description": "Noise cancelling", "price": Decimal("199.99"), "version": 1,
     "created_at": "2024-01-01T00:00:00+00:00", "created_by": "seed",
     "updated_at": "2024-01-01T00:00:00+00:00", "updated_by": "seed"},
    {"id": "prod_456", "title": "USB-C Cable", "category": "Electronics", "price": Decimal("12.99"), "version": 1,
     "created_at": "2024-01-01T00:00:00+00:00", "created_by": "seed",
     "updated_at": "2024-01-01T00:00:00+00:00", "updated_by": "seed"},
    {"id": "prod_789", "title": "Ceramic Mug", "category": "Home", "price": Decimal("8.49"), "version": 1,
     "created_at": "2024-01-01T00:00:00+00:00", "created_by": "seed",
     "updated_at": "2024-01-01T00:00:00+00:00", "updated_by": "seed"},
]


def _purge_modules():
    """Forget the shared layer and handlers so every test starts clean."""
    for name in list(sys.modules):
        if name == "common" or name.startswith(("common.", "lambda_handler_")):
            del sys.modules[name]


@pytest.fixture(autouse=True)
def fresh_modules():
    _purge_modules()
    yield
    _purge_modules()


@pytest.fixture
def table(monkeypatch):
    """A fresh Products table (3 seeded items) in a fake DynamoDB. Never touches real AWS."""
    import boto3
    from moto import mock_aws

    for var in ("AWS_PROFILE", "AWS_ENDPOINT_URL", "AWS_SESSION_TOKEN"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("TABLE_NAME", "Products")

    with mock_aws():
        t = boto3.resource("dynamodb").create_table(
            TableName="Products",
            KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
            AttributeDefinitions=[
                {"AttributeName": "id", "AttributeType": "S"},
                {"AttributeName": "category", "AttributeType": "S"},
            ],
            GlobalSecondaryIndexes=[{
                "IndexName": "category-index",
                "KeySchema": [{"AttributeName": "category", "KeyType": "HASH"}],
                "Projection": {"ProjectionType": "ALL"},
            }],
            BillingMode="PAY_PER_REQUEST",
        )
        for item in SEED:
            t.put_item(Item=item)
        yield t


@pytest.fixture
def bucket(table):
    """A fresh images bucket in the fake S3 (same moto session as the table). Returns a boto3 S3 client."""
    import boto3

    client = boto3.client("s3", region_name="us-east-1")
    client.create_bucket(Bucket="test-images")
    os.environ["BUCKET_NAME"] = "test-images"
    yield client
    os.environ.pop("BUCKET_NAME", None)


@pytest.fixture
def load_handler(table):
    """load_handler("create_product") -> that Lambda's `handler` function."""

    def _load(folder):
        path = os.path.join(ROOT, "lambdas", folder, "lambda_function.py")
        spec = importlib.util.spec_from_file_location(f"lambda_handler_{folder}", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module.handler

    return _load


@pytest.fixture
def products_db(table):
    """The shared DynamoDB module (same instance the handlers import)."""
    return importlib.import_module("common.products_db")


@pytest.fixture
def call():
    """call(handler, event) -> (status_code, parsed_body_or_None)."""

    def _call(handler, event):
        res = handler(event, None)
        body = res.get("body")
        return res["statusCode"], (json.loads(body) if body else None)

    return _call


@pytest.fixture
def ValidationError(products_db):
    """The ValidationError class the freshly loaded code raises (modules are reloaded per test)."""
    return importlib.import_module("common.errors").ValidationError


@pytest.fixture
def errors(products_db):
    """The freshly loaded error classes (modules are reloaded per test)."""
    return importlib.import_module("common.errors")


@pytest.fixture
def events():
    """API Gateway event factory: events.get_product("prod_123"), events.create_product({...}), ..."""
    from tests.events import APIGatewayEvents

    return APIGatewayEvents


@pytest.fixture
def s3_events():
    """S3 trigger event factory: s3_events.object_created("products/prod_123/main.jpg")."""
    from tests.events import S3Events

    return S3Events


def load_script(name):
    """Import scripts/<name>.py (scripts/ is not a package)."""
    path = os.path.join(ROOT, "scripts", f"{name}.py")
    spec = importlib.util.spec_from_file_location(f"script_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def app_functions(template):
    """{logical id: resource} of OUR Lambdas, ignoring CDK's own helper Lambdas
    (e.g. the one that empties a dev bucket before it is deleted).

    Accepts an assertions.Template or a plain template dict.
    """
    resources = (template.find_resources("AWS::Lambda::Function") if hasattr(template, "find_resources")
                 else {k: v for k, v in template["Resources"].items() if v["Type"] == "AWS::Lambda::Function"})
    return {k: v for k, v in resources.items() if v["Properties"].get("Handler") == "lambda_function.handler"}
