"""The local-testing tooling (events, local template, DynamoDB Local seed) must not drift from the real app."""
import json
import os

import aws_cdk as core
import aws_cdk.assertions as assertions
import pytest

from aws_learning.aws_learning_stack import AwsLearningStack
from tests.conftest import ROOT, load_script

EVENTS_DIR = os.path.join(ROOT, "events")


def synthesized_template(stage="dev"):
    # The cdk CLI turns this on; it is what tells SAM where each Lambda's code and layer live on disk.
    app = core.App(context={"aws:cdk:enable-asset-metadata": True})
    return assertions.Template.from_stack(AwsLearningStack(app, f"s-{stage}", stage_name=stage)).to_json()


# ---------- events/*.json ----------

def test_event_files_match_the_event_factory():
    """If this fails, run `make events` (python scripts/generate_events.py)."""
    gen = load_script("generate_events")
    on_disk = {f[:-5] for f in os.listdir(EVENTS_DIR) if f.endswith(".json")}
    assert on_disk == set(gen.EVENTS)
    for name, event in gen.EVENTS.items():
        with open(os.path.join(EVENTS_DIR, f"{name}.json")) as f:
            assert json.load(f) == event, f"events/{name}.json is out of date"


def test_event_files_work_against_the_seeded_local_table(table, load_handler, call):
    """Run every events/*.json through its real handler on the same data `make local-seed` loads."""
    db = load_script("local_dynamodb")
    for item in table.scan()["Items"]:
        table.delete_item(Key={"id": item["id"]})
    db.seed(table)

    expected = {
        "get-product": ("get_product", 200),
        "get-products": ("get_all_products", 200),
        "get-products-by-category": ("get_all_products", 200),
        "create-product": ("create_product", 201),
        "update-product": ("update_product", 200),
        "delete-product": ("delete_product", 204),
    }
    for name, (folder, status) in expected.items():
        with open(os.path.join(EVENTS_DIR, f"{name}.json")) as f:
            event = json.load(f)
        assert call(load_handler(folder), event)[0] == status, name


# ---------- scripts/make_local_template.py ----------

@pytest.fixture
def mk():
    return load_script("make_local_template")


def test_every_lambda_gets_the_local_environment(mk):
    local = mk.build_local_template(synthesized_template(), endpoint="http://host.docker.internal:8000")
    functions = [r for r in local["Resources"].values() if r["Type"] == "AWS::Lambda::Function"]
    assert len(functions) == 5
    for fn in functions:
        env = fn["Properties"]["Environment"]["Variables"]
        assert env["AWS_ENDPOINT_URL_DYNAMODB"] == "http://host.docker.internal:8000"
        assert env["TABLE_NAME"] == "Products"  # replaced the CloudFormation Ref to the real table
        assert env["STAGE_NAME"] == "local"
        assert env["AWS_ACCESS_KEY_ID"] and env["AWS_SECRET_ACCESS_KEY"]


def test_layers_and_code_assets_are_kept_so_sam_can_find_them(mk):
    original = synthesized_template()
    local = mk.build_local_template(original)
    for logical_id, r in original["Resources"].items():
        if r["Type"] in ("AWS::Lambda::Function", "AWS::Lambda::LayerVersion"):
            assert local["Resources"][logical_id]["Metadata"] == r["Metadata"]  # aws:asset:path
    assert any(r["Type"] == "AWS::Lambda::LayerVersion" for r in local["Resources"].values())


def test_the_source_template_and_the_stack_are_not_modified(mk):
    original = synthesized_template()
    snapshot = json.dumps(original, sort_keys=True)
    mk.build_local_template(original)
    assert json.dumps(original, sort_keys=True) == snapshot
    for fn in (r for r in original["Resources"].values() if r["Type"] == "AWS::Lambda::Function"):
        assert "AWS_ENDPOINT_URL_DYNAMODB" not in fn["Properties"]["Environment"]["Variables"]


def test_bootstrap_check_is_dropped_locally(mk):
    local = mk.build_local_template(synthesized_template())
    assert "BootstrapVersion" not in local.get("Parameters", {})
    assert "Rules" not in local


def test_resolve_finds_the_logical_id_sam_needs(mk):
    template = synthesized_template()
    logical_id = mk.find_function_id(template, "GetProductFn")
    assert logical_id.startswith("GetProductFn") and template["Resources"][logical_id]["Type"] == "AWS::Lambda::Function"


def test_resolve_does_not_confuse_similar_names(mk):
    template = synthesized_template()
    assert mk.find_function_id(template, "GetAllProductsFn") != mk.find_function_id(template, "GetProductFn")


def test_resolve_unknown_name_fails_with_a_helpful_message(mk):
    with pytest.raises(SystemExit, match="Known:"):
        mk.find_function_id(synthesized_template(), "NopeFn")


# ---------- scripts/local_dynamodb.py ----------

@pytest.fixture
def local_db():
    return load_script("local_dynamodb")


def test_local_table_definition_matches_the_cdk_table(local_db):
    cdk_table = next(iter(
        assertions.Template.from_json(synthesized_template()).find_resources("AWS::DynamoDB::Table").values()))["Properties"]
    ours = local_db.TABLE_DEFINITION
    assert cdk_table["KeySchema"] == ours["KeySchema"]
    assert cdk_table["BillingMode"] == ours["BillingMode"]
    assert sorted(cdk_table["AttributeDefinitions"], key=str) == sorted(ours["AttributeDefinitions"], key=str)
    cdk_gsi, our_gsi = cdk_table["GlobalSecondaryIndexes"][0], ours["GlobalSecondaryIndexes"][0]
    assert (cdk_gsi["IndexName"], cdk_gsi["KeySchema"], cdk_gsi["Projection"]) == (
        our_gsi["IndexName"], our_gsi["KeySchema"], our_gsi["Projection"])


def test_create_table_and_seed_on_a_fresh_database(local_db, table):
    import boto3
    table.delete()
    ddb = boto3.resource("dynamodb")
    created = local_db.create_table(ddb)
    assert local_db.seed(created) == 3
    assert created.scan()["Count"] == 3
    assert {i["id"] for i in created.query(
        IndexName="category-index",
        KeyConditionExpression=boto3.dynamodb.conditions.Key("category").eq("Electronics"))["Items"]} == {"prod_123", "prod_456"}


def test_create_table_is_idempotent_and_keeps_data_unless_reset(local_db, table):
    import boto3
    ddb = boto3.resource("dynamodb")
    table.put_item(Item={"id": "mine", "title": "Mine"})
    assert local_db.create_table(ddb).get_item(Key={"id": "mine"}).get("Item")  # untouched
    fresh = local_db.create_table(ddb, reset=True)
    assert "Item" not in fresh.get_item(Key={"id": "mine"})


def test_sample_products_are_valid_for_the_api(local_db, products_db):
    """Seeded data must be something the API itself would accept (valid categories, prices, ...)."""
    import importlib
    parse = importlib.import_module("common.product_schema").parse_product_input
    for p in local_db.SAMPLE_PRODUCTS:
        parse({k: (float(v) if k == "price" else v) for k, v in p.items()})
