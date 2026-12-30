import functools
import json
import logging
from decimal import Decimal

from common.errors import ConflictError, NotFoundError, ValidationError

CORS_HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Authorization",
}

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def decimal_serializer(obj):
    """DynamoDB returns numbers as Decimal and string sets as set; json can't serialize either."""
    if isinstance(obj, Decimal):
        # whole numbers (e.g. version 3) stay integers; prices become 199.99
        return int(obj) if obj == obj.to_integral_value() else float(obj)
    if isinstance(obj, (set, frozenset)):
        return sorted(obj)
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")


def create_success_response(status_code, data=None):
    """API Gateway response; data=None gives an empty body (e.g. 204)."""
    return {
        "statusCode": status_code,
        "headers": CORS_HEADERS,
        "body": json.dumps(data, default=decimal_serializer) if data is not None else "",
    }


def create_error_response(status_code, message):
    return {
        "statusCode": status_code,
        "headers": CORS_HEADERS,
        "body": json.dumps({"error": message}),
    }


def handle_errors(fn):
    """Wrap a Lambda handler so errors become proper HTTP responses.

    - ValidationError  -> 400 with its message (the client's fault)
    - NotFoundError    -> 404
    - ConflictError    -> 409 (duplicate id, or the product changed since the client read it)
    - anything else    -> logged traceback + generic 500 (nothing internal leaks)
    """

    @functools.wraps(fn)
    def wrapper(event, context):
        try:
            return fn(event, context)
        except ValidationError as e:
            return create_error_response(400, str(e))
        except NotFoundError as e:
            return create_error_response(404, str(e))
        except ConflictError as e:
            return create_error_response(409, str(e))
        except Exception:
            logger.exception("Unhandled error")
            return create_error_response(500, "Internal server error")

    return wrapper
