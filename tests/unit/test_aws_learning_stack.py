import aws_cdk as core
import aws_cdk.assertions as assertions

from aws_learning.aws_learning_stack import AwsLearningStack


def test_get_product_lambda_and_route():
    app = core.App()
    stack = AwsLearningStack(app, "aws-learning", stage_name="dev")
    template = assertions.Template.from_stack(stack)

    template.resource_count_is("AWS::Lambda::Function", 5)
    template.resource_count_is("AWS::Lambda::LayerVersion", 2)
    template.has_resource_properties("AWS::ApiGateway::Method", {"HttpMethod": "GET"})


def test_cors_preflight_is_handled_by_api_gateway():
    app = core.App()
    stack = AwsLearningStack(app, "aws-learning-cors", stage_name="dev")
    template = assertions.Template.from_stack(stack)

    # one mock OPTIONS method per resource (/, /products, /products/{id}); no Lambda involved
    options = template.find_resources("AWS::ApiGateway::Method", {"Properties": {"HttpMethod": "OPTIONS"}})
    assert len(options) == 3
    template.resource_count_is("AWS::Lambda::Function", 5)
    template.has_resource_properties("AWS::ApiGateway::Method", {
        "HttpMethod": "OPTIONS",
        "Integration": {
            "IntegrationResponses": assertions.Match.array_with([
                assertions.Match.object_like({
                    "ResponseParameters": assertions.Match.object_like({
                        "method.response.header.Access-Control-Allow-Headers": "'Content-Type,Authorization'",
                    }),
                }),
            ]),
        },
    })


def _template(stage):
    app = core.App()
    return assertions.Template.from_stack(AwsLearningStack(app, f"s-{stage}", stage_name=stage))


def test_api_stage_name_follows_parameter():
    for stage in ("dev", "prod"):
        _template(stage).has_resource_properties("AWS::ApiGateway::Stage", {"StageName": stage})


def test_lambdas_know_which_stage_they_run_in():
    for stage in ("dev", "prod"):
        _template(stage).has_resource_properties("AWS::Lambda::Function", {
            "Environment": {"Variables": {"STAGE_NAME": stage}},
        })


def test_app_defines_independent_dev_and_prod_stacks():
    import runpy
    import os

    root = os.path.join(os.path.dirname(__file__), "..", "..")
    cwd = os.getcwd()
    os.chdir(root)  # CDK asset paths are relative to the project root
    try:
        captured = {}
        orig = core.App.synth

        def spy(self, *a, **kw):
            captured["app"] = self
            return orig(self, *a, **kw)

        core.App.synth = spy
        try:
            runpy.run_path("app.py")
        finally:
            core.App.synth = orig
    finally:
        os.chdir(cwd)

    names = sorted(s.stack_name for s in captured["app"].node.children if hasattr(s, "stack_name"))
    assert names == ["AwsLearningStack-dev", "AwsLearningStack-prod"]


# ---------- DynamoDB ----------

def test_products_table_matches_the_data_model():
    t = _template("dev")
    t.resource_count_is("AWS::DynamoDB::Table", 1)
    t.has_resource_properties("AWS::DynamoDB::Table", {
        "KeySchema": [{"AttributeName": "id", "KeyType": "HASH"}],
        "BillingMode": "PAY_PER_REQUEST",
        "GlobalSecondaryIndexes": [assertions.Match.object_like({
            "IndexName": "category-index",
            "KeySchema": [{"AttributeName": "category", "KeyType": "HASH"}],
            "Projection": {"ProjectionType": "ALL"},
        })],
    })


def test_every_lambda_gets_the_table_name():
    t = _template("dev")
    functions = t.find_resources("AWS::Lambda::Function")
    assert len(functions) == 5
    for fn in functions.values():
        assert "TABLE_NAME" in fn["Properties"]["Environment"]["Variables"]


def test_dev_data_is_disposable_but_prod_data_is_retained():
    dev = _template("dev").find_resources("AWS::DynamoDB::Table")
    prod = _template("prod").find_resources("AWS::DynamoDB::Table")
    assert [r["DeletionPolicy"] for r in dev.values()] == ["Delete"]
    assert [r["DeletionPolicy"] for r in prod.values()] == ["Retain"]


def _actions_by_function(template):
    """{lambda logical-id prefix: set of dynamodb actions its role may use}"""
    result = {}
    for policy in template.find_resources("AWS::IAM::Policy").values():
        actions = set()
        for stmt in policy["Properties"]["PolicyDocument"]["Statement"]:
            acts = stmt["Action"] if isinstance(stmt["Action"], list) else [stmt["Action"]]
            actions |= {a for a in acts if a.startswith("dynamodb:")}
        role = policy["Properties"]["Roles"][0]["Ref"]
        result[role] = actions
    return result


def test_each_function_gets_only_the_dynamodb_actions_it_needs():
    perms = _actions_by_function(_template("dev"))

    def actions(fn_name):  # role logical ids look like "GetProductFnServiceRoleBF70450F"
        (role,) = [r for r in perms if r.startswith(fn_name + "ServiceRole")]
        return perms[role]

    assert "dynamodb:GetItem" in actions("GetProductFn")
    assert {"dynamodb:Scan", "dynamodb:Query"} <= actions("GetAllProductsFn")
    assert actions("CreateProductFn") == {"dynamodb:PutItem"}  # put_item with attribute_not_exists
    assert actions("UpdateProductFn") == {"dynamodb:GetItem", "dynamodb:UpdateItem"}  # GetItem tells 404 from 409
    assert actions("DeleteProductFn") == {"dynamodb:DeleteItem"}
    for reader in ("GetProductFn", "GetAllProductsFn"):  # readers can't write
        assert not actions(reader) & {"dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:DeleteItem"}
    assert not any("dynamodb:*" in actions(f) for f in
                   ("GetProductFn", "GetAllProductsFn", "CreateProductFn", "UpdateProductFn", "DeleteProductFn"))


def test_only_functions_that_validate_input_get_the_pydantic_layer():
    t = _template("dev")
    layers = {t_id.split("Fn")[0]: len(fn["Properties"]["Layers"])
              for t_id, fn in t.find_resources("AWS::Lambda::Function").items()}
    assert layers["CreateProduct"] == layers["UpdateProduct"] == 2  # common + dependencies
    assert layers["GetProduct"] == layers["GetAllProducts"] == layers["DeleteProduct"] == 1


def test_lambdas_and_layers_target_the_architecture_the_dependencies_are_built_for():
    t = _template("dev")
    for fn in t.find_resources("AWS::Lambda::Function").values():
        assert fn["Properties"]["Architectures"] == ["x86_64"]
    for layer in t.find_resources("AWS::Lambda::LayerVersion").values():
        assert layer["Properties"]["CompatibleArchitectures"] == ["x86_64"]


def test_pydantic_is_declared_for_the_dependencies_layer():
    import os
    reqs = open(os.path.join(os.path.dirname(__file__), "..", "..", "layers", "dependencies", "requirements.txt")).read()
    assert "pydantic" in reqs
