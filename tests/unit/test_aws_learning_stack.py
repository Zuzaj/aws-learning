import aws_cdk as core
import aws_cdk.assertions as assertions

from aws_learning.aws_learning_stack import AwsLearningStack


def test_get_product_lambda_and_route():
    app = core.App()
    stack = AwsLearningStack(app, "aws-learning")
    template = assertions.Template.from_stack(stack)

    template.resource_count_is("AWS::Lambda::Function", 5)
    template.resource_count_is("AWS::Lambda::LayerVersion", 1)
    template.has_resource_properties("AWS::ApiGateway::Method", {"HttpMethod": "GET"})


def test_cors_preflight_is_handled_by_api_gateway():
    app = core.App()
    stack = AwsLearningStack(app, "aws-learning-cors")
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
