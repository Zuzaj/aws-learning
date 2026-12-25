from aws_cdk import (
    Duration,
    Stack,
    aws_apigateway as apigw,
    aws_lambda as _lambda,
)
from constructs import Construct


class AwsLearningStack(Stack):

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Shared code (responses, product data access) used by all functions
        common_layer = _lambda.LayerVersion(
            self, "CommonLayer",
            code=_lambda.Code.from_asset("layers/common"),
            compatible_runtimes=[_lambda.Runtime.PYTHON_3_12],
        )

        get_product_fn = self._fn("GetProductFn", "get_product", common_layer)

        # GET /products/{id}
        api = apigw.RestApi(self, "ShopApi")
        product = api.root.add_resource("products").add_resource("{id}")
        product.add_method("GET", apigw.LambdaIntegration(get_product_fn))

    def _fn(self, name: str, folder: str, *layers: _lambda.ILayerVersion, **kw):
        """Lambda with the project's shared defaults."""
        return _lambda.Function(
            self, name,
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="lambda_function.handler",
            code=_lambda.Code.from_asset(f"lambdas/{folder}"),
            layers=list(layers),
            timeout=Duration.seconds(10),
            **kw,
        )
