import aws_cdk as core
import aws_cdk.assertions as assertions

from aws_learning.aws_learning_stack import AwsLearningStack


def test_get_product_lambda_and_route():
    app = core.App()
    stack = AwsLearningStack(app, "aws-learning")
    template = assertions.Template.from_stack(stack)

    template.resource_count_is("AWS::Lambda::Function", 1)
    template.resource_count_is("AWS::Lambda::LayerVersion", 1)
    template.has_resource_properties("AWS::ApiGateway::Method", {"HttpMethod": "GET"})
