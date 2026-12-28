import aws_cdk as core
import aws_cdk.assertions as assertions

from aws_learning.aws_learning_stack import AwsLearningStack


def test_get_product_lambda_and_route():
    app = core.App()
    stack = AwsLearningStack(app, "aws-learning", stage_name="dev")
    template = assertions.Template.from_stack(stack)

    template.resource_count_is("AWS::Lambda::Function", 5)
    template.resource_count_is("AWS::Lambda::LayerVersion", 1)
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
