"""Factory for API Gateway (REST API, Lambda proxy) events, for tests.

Builds events with the same shape API Gateway sends, so handler tests don't have to
hand-write dicts. Use the `events` fixture:

    event = events.get_product("prod_123")
    event = events.create_product({"title": "Mouse", ...}, user_arn="arn:aws:iam::1:user/admin")
    event = events.update_product(None, {...})        # no id -> pathParameters is None
    event = events.create_product(raw_body="{oops")   # body that is not valid JSON
"""
import json
from urllib.parse import quote_plus


class APIGatewayEvents:
    STAGE = "test"

    @staticmethod
    def _event(method, resource, path, *, path_params=None, query=None, body=None, user_arn=None):
        return {
            "httpMethod": method,
            "resource": resource,  # route template, e.g. /products/{id}
            "path": path,  # actual path, e.g. /products/prod_123
            "pathParameters": path_params,  # None (not {}) when the route has no parameters
            "queryStringParameters": query,  # None when there is no query string
            "headers": {"Content-Type": "application/json"},
            "body": body,  # always a string (or None), never a dict
            "isBase64Encoded": False,
            "requestContext": {
                "httpMethod": method,
                "resourcePath": resource,
                "stage": APIGatewayEvents.STAGE,
                # userArn is null unless the route uses IAM auth
                "identity": {"userArn": user_arn, "sourceIp": "127.0.0.1"},
            },
        }

    @staticmethod
    def _body(data, raw_body):
        if raw_body is not None:
            return raw_body  # lets a test send invalid JSON
        return json.dumps(data) if data is not None else None

    @classmethod
    def get_product(cls, product_id):
        """GET /products/{id}. product_id=None simulates a missing path parameter."""
        return cls._event(
            "GET", "/products/{id}", f"/products/{product_id or ''}",
            path_params={"id": product_id} if product_id else None,
        )

    @classmethod
    def get_products(cls, category=None):
        """GET /products, optionally ?category=..."""
        return cls._event(
            "GET", "/products", "/products",
            query={"category": category} if category else None,
        )

    @classmethod
    def create_product(cls, data=None, *, raw_body=None, user_arn=None):
        """POST /products with `data` serialized as the JSON body."""
        return cls._event(
            "POST", "/products", "/products",
            body=cls._body(data, raw_body), user_arn=user_arn,
        )

    @classmethod
    def update_product(cls, product_id, data=None, *, raw_body=None, user_arn=None):
        """PUT /products/{id}. product_id=None simulates a missing path parameter."""
        return cls._event(
            "PUT", "/products/{id}", f"/products/{product_id or ''}",
            path_params={"id": product_id} if product_id else None,
            body=cls._body(data, raw_body), user_arn=user_arn,
        )

    @classmethod
    def delete_product(cls, product_id):
        """DELETE /products/{id}. product_id=None simulates a missing path parameter."""
        return cls._event(
            "DELETE", "/products/{id}", f"/products/{product_id or ''}",
            path_params={"id": product_id} if product_id else None,
        )

    @classmethod
    def get_image_upload_url(cls, product_id, image_type=None):
        """GET /products/{id}/images/upload-url[?type=...]."""
        return cls._event(
            "GET", "/products/{id}/images/upload-url", f"/products/{product_id or ''}/images/upload-url",
            path_params={"id": product_id} if product_id else None,
            query={"type": image_type} if image_type else None,
        )

    @classmethod
    def get_image_download_url(cls, product_id, image_type=None):
        """GET /products/{id}/images/download-url[?type=...]."""
        return cls._event(
            "GET", "/products/{id}/images/download-url", f"/products/{product_id or ''}/images/download-url",
            path_params={"id": product_id} if product_id else None,
            query={"type": image_type} if image_type else None,
        )


class S3Events:
    """Events S3 sends to a Lambda trigger (not API Gateway)."""

    @staticmethod
    def object_created(*keys, bucket="test-images"):
        """One record per key. Keys are URL-encoded like S3 does it (space -> +, '=' -> %3D)."""
        return {"Records": [{
            "eventSource": "aws:s3",
            "eventName": "ObjectCreated:Put",
            "s3": {
                "bucket": {"name": bucket, "arn": f"arn:aws:s3:::{bucket}"},
                "object": {"key": quote_plus(key, safe="/"), "size": 1024},
            },
        } for key in keys]}
