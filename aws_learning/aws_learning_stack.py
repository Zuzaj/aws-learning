from aws_cdk import (
    CfnOutput,
    Duration,
    Stack,
    aws_apigateway as apigw,
    aws_lambda as _lambda,
)
from constructs import Construct


class AwsLearningStack(Stack):

    def __init__(self, scope: Construct, construct_id: str, *, stage_name: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)
        self.stage_name = stage_name  # "dev" or "prod": same code, separate stack per environment

        # Shared code (responses, product data access) used by all functions
        common_layer = _lambda.LayerVersion(
            self, "CommonLayer",
            code=_lambda.Code.from_asset("layers/common"),
            compatible_runtimes=[_lambda.Runtime.PYTHON_3_12],
        )

        get_product_fn = self._fn("GetProductFn", "get_product", common_layer)
        get_all_products_fn = self._fn("GetAllProductsFn", "get_all_products", common_layer)

        # GET /products
        # CORS preflight (OPTIONS) is answered by API Gateway itself on every route.
        # Keep allow_headers in sync with CORS_HEADERS in layers/common/.../responses.py
        api = apigw.RestApi(
            self, "ShopApi",
            rest_api_name=f"ShopApi-{stage_name}",
            deploy_options=apigw.StageOptions(stage_name=stage_name),
            default_cors_preflight_options=apigw.CorsOptions(
                allow_origins=apigw.Cors.ALL_ORIGINS,
                allow_methods=apigw.Cors.ALL_METHODS,
                allow_headers=["Content-Type", "Authorization"],
            ),
        )
        products = api.root.add_resource("products")
        products.add_method("GET", apigw.LambdaIntegration(get_all_products_fn))

        # GET /products/{id}
        product = products.add_resource("{id}")
        product.add_method("GET", apigw.LambdaIntegration(get_product_fn))

        # POST /products
        create_product_fn = self._fn("CreateProductFn", "create_product", common_layer)
        products.add_method("POST", apigw.LambdaIntegration(create_product_fn))

        # PUT /products/{id}
        update_product_fn = self._fn("UpdateProductFn", "update_product", common_layer)
        product.add_method("PUT", apigw.LambdaIntegration(update_product_fn))

        # DELETE /products/{id}
        delete_product_fn = self._fn("DeleteProductFn", "delete_product", common_layer)
        product.add_method("DELETE", apigw.LambdaIntegration(delete_product_fn))

        CfnOutput(self, "ProductsApiUrl", value=api.url)

    def _fn(self, name: str, folder: str, *layers: _lambda.ILayerVersion, **kw):
        """Lambda with the project's shared defaults."""
        return _lambda.Function(
            self, name,
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="lambda_function.handler",
            code=_lambda.Code.from_asset(f"lambdas/{folder}"),
            layers=list(layers),
            timeout=Duration.seconds(10),
            environment={"STAGE_NAME": self.stage_name},
            **kw,
        )
