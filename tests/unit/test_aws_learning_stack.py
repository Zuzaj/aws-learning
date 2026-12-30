import json

import aws_cdk as core
import aws_cdk.assertions as assertions

from aws_learning.aws_learning_stack import AwsLearningStack
from tests.conftest import app_functions


def test_get_product_lambda_and_route():
    app = core.App()
    stack = AwsLearningStack(app, "aws-learning", stage_name="dev")
    template = assertions.Template.from_stack(stack)

    assert len(app_functions(template)) == 8
    template.resource_count_is("AWS::Lambda::LayerVersion", 2)
    template.has_resource_properties("AWS::ApiGateway::Method", {"HttpMethod": "GET"})


def test_cors_preflight_is_handled_by_api_gateway():
    app = core.App()
    stack = AwsLearningStack(app, "aws-learning-cors", stage_name="dev")
    template = assertions.Template.from_stack(stack)

    # one mock OPTIONS method per resource (/, /products, /products/{id}); no Lambda involved
    options = template.find_resources("AWS::ApiGateway::Method", {"Properties": {"HttpMethod": "OPTIONS"}})
    assert len(options) == 6  # /, /products, /{id}, /images, /upload-url, /download-url
    assert len(app_functions(template)) == 8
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
    functions = app_functions(t)
    assert len(functions) == 8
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
              for t_id, fn in app_functions(t).items()}
    assert layers["CreateProduct"] == layers["UpdateProduct"] == 2  # common + dependencies
    assert layers["GetProduct"] == layers["GetAllProducts"] == layers["DeleteProduct"] == 1


def test_lambdas_and_layers_target_the_architecture_the_dependencies_are_built_for():
    t = _template("dev")
    for fn in app_functions(t).values():
        assert fn["Properties"]["Architectures"] == ["x86_64"]
    for layer in t.find_resources("AWS::Lambda::LayerVersion").values():
        assert layer["Properties"]["CompatibleArchitectures"] == ["x86_64"]


def test_pydantic_is_declared_for_the_dependencies_layer():
    import os
    reqs = open(os.path.join(os.path.dirname(__file__), "..", "..", "layers", "dependencies", "requirements.txt")).read()
    assert "pydantic" in reqs


# ---------- S3: product images bucket ----------

def test_images_bucket_is_private_versioned_and_encrypted():
    t = _template("dev")
    t.resource_count_is("AWS::S3::Bucket", 1)
    t.has_resource_properties("AWS::S3::Bucket", {
        "VersioningConfiguration": {"Status": "Enabled"},
        "PublicAccessBlockConfiguration": {
            "BlockPublicAcls": True, "BlockPublicPolicy": True,
            "IgnorePublicAcls": True, "RestrictPublicBuckets": True,
        },
        "BucketEncryption": {"ServerSideEncryptionConfiguration": [
            assertions.Match.object_like({"ServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}})]},
    })


def test_images_bucket_refuses_plain_http():
    _template("dev").has_resource_properties("AWS::S3::BucketPolicy", {
        "PolicyDocument": {"Statement": assertions.Match.array_with([assertions.Match.object_like({
            "Effect": "Deny",
            "Condition": {"Bool": {"aws:SecureTransport": "false"}},
        })])},
    })


def test_dev_bucket_is_disposable_but_prod_bucket_is_kept():
    dev, prod = _template("dev"), _template("prod")
    assert [r["DeletionPolicy"] for r in dev.find_resources("AWS::S3::Bucket").values()] == ["Delete"]
    assert [r["DeletionPolicy"] for r in prod.find_resources("AWS::S3::Bucket").values()] == ["Retain"]
    dev.resource_count_is("Custom::S3AutoDeleteObjects", 1)  # empties the bucket so dev can be destroyed
    prod.resource_count_is("Custom::S3AutoDeleteObjects", 0)


def test_bucket_name_is_published_as_a_stack_output():
    assert "ProductImagesBucketName" in _template("dev").find_outputs("*")


def _statements_for(template, function_prefix):
    """All IAM statements attached to the role of the function whose id starts with function_prefix."""
    out = []
    for policy in template.find_resources("AWS::IAM::Policy").values():
        if policy["Properties"]["Roles"][0]["Ref"].startswith(function_prefix + "ServiceRole"):
            out += policy["Properties"]["PolicyDocument"]["Statement"]
    return out


def _s3(statements):
    return [s for s in statements
            if any(a.startswith("s3:") for a in (s["Action"] if isinstance(s["Action"], list) else [s["Action"]]))]


def test_no_existing_function_can_touch_the_images_bucket():
    t = _template("dev")
    for fn in ("GetProductFn", "GetAllProductsFn", "CreateProductFn", "UpdateProductFn", "DeleteProductFn"):
        assert _s3(_statements_for(t, fn)) == [], fn


def test_images_access_grants_exactly_the_course_permissions():
    """GetObject/PutObject/DeleteObject on <bucket>/*, ListBucket on the bucket, nothing else."""
    app = core.App()
    stack = AwsLearningStack(app, "probe", stage_name="dev")
    stack._fn("ImagesProbeFn", "get_product", images_access=True)  # no real function uses the bucket yet
    t = assertions.Template.from_stack(stack)

    statements = _s3(_statements_for(t, "ImagesProbeFn"))
    by_actions = {tuple(sorted(s["Action"] if isinstance(s["Action"], list) else [s["Action"]])): s for s in statements}
    assert set(by_actions) == {
        ("s3:DeleteObject", "s3:GetObject", "s3:PutObject"),
        ("s3:ListBucket",),
    }
    assert all(s["Effect"] == "Allow" for s in statements)

    objects = by_actions[("s3:DeleteObject", "s3:GetObject", "s3:PutObject")]["Resource"]
    bucket = by_actions[("s3:ListBucket",)]["Resource"]
    assert "/*" in json.dumps(objects)  # the files in the bucket...
    assert "/*" not in json.dumps(bucket)  # ...but ListBucket applies to the bucket itself
    assert "ProductImagesBucket" in json.dumps(objects) and "ProductImagesBucket" in json.dumps(bucket)


def test_only_functions_with_images_access_get_the_bucket_name():
    app = core.App()
    stack = AwsLearningStack(app, "probe", stage_name="dev")
    stack._fn("ImagesProbeFn", "get_product", images_access=True)
    fns = app_functions(assertions.Template.from_stack(stack))

    with_bucket = [k for k, f in fns.items() if "BUCKET_NAME" in f["Properties"]["Environment"]["Variables"]]
    # the two presigned-URL functions and the probe; none of the product CRUD functions or the S3 trigger
    assert sorted(k[:-8] for k in with_bucket) == ["GetImageDownloadUrlFn", "GetImageUploadUrlFn", "ImagesProbeFn"]


# ---------- S3: presigned-URL routes and the upload trigger ----------

def _s3_actions(template, function_prefix):
    return {a: s["Resource"] for s in _s3(_statements_for(template, function_prefix))
            for a in (s["Action"] if isinstance(s["Action"], list) else [s["Action"]])}


def test_image_routes_exist_under_products_id():
    t = _template("dev")
    for path in ("images", "upload-url", "download-url"):
        t.has_resource_properties("AWS::ApiGateway::Resource", {"PathPart": path})
    methods = [m["Properties"]["HttpMethod"] for m in t.find_resources(
        "AWS::ApiGateway::Method", {"Properties": {"Integration": {"Type": "AWS_PROXY"}}}).values()]
    assert methods.count("GET") == 4  # /products, /products/{id}, upload-url, download-url


def test_upload_url_function_can_only_put_objects_and_read_its_product():
    t = _template("dev")
    assert set(_s3_actions(t, "GetImageUploadUrlFn")) == {"s3:PutObject"}  # signs the URL, nothing else
    dynamo = {a for s in _statements_for(t, "GetImageUploadUrlFn") for a in
              (s["Action"] if isinstance(s["Action"], list) else [s["Action"]]) if a.startswith("dynamodb:")}
    assert dynamo == {"dynamodb:GetItem"}


def test_download_url_function_can_only_get_objects_and_list_the_bucket():
    actions = _s3_actions(_template("dev"), "GetImageDownloadUrlFn")
    assert set(actions) == {"s3:GetObject", "s3:ListBucket"}
    assert "/*" in json.dumps(actions["s3:GetObject"]) and "/*" not in json.dumps(actions["s3:ListBucket"])


def test_s3_trigger_function_needs_no_bucket_access_and_only_updates_items():
    t = _template("dev")
    assert _s3_actions(t, "ProcessProductImageFn") == {}  # everything it needs is in the event
    dynamo = {a for s in _statements_for(t, "ProcessProductImageFn") for a in
              (s["Action"] if isinstance(s["Action"], list) else [s["Action"]]) if a.startswith("dynamodb:")}
    assert dynamo == {"dynamodb:UpdateItem"}
    env = app_functions(t)
    trigger = next(f for k, f in env.items() if k.startswith("ProcessProductImageFn"))
    assert "BUCKET_NAME" not in trigger["Properties"]["Environment"]["Variables"]


def test_uploading_a_jpg_under_products_invokes_the_trigger():
    t = _template("dev")
    t.has_resource_properties("Custom::S3BucketNotifications", {
        "NotificationConfiguration": {"LambdaFunctionConfigurations": [assertions.Match.object_like({
            "Events": ["s3:ObjectCreated:*"],
            "Filter": {"Key": {"FilterRules": [
                {"Name": "suffix", "Value": ".jpg"},
                {"Name": "prefix", "Value": "products/"},
            ]}},
        })]},
    })
    t.has_resource_properties("AWS::Lambda::Permission", {"Action": "lambda:InvokeFunction", "Principal": "s3.amazonaws.com"})


def test_bucket_allows_browser_uploads_with_presigned_urls():
    _template("dev").has_resource_properties("AWS::S3::Bucket", {
        "CorsConfiguration": {"CorsRules": [assertions.Match.object_like({
            "AllowedMethods": ["PUT", "GET"], "AllowedHeaders": ["*"],
        })]},
    })
