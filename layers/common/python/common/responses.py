import functools
import json
import logging

CORS_HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Authorization",
}


def create_response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": CORS_HEADERS,
        "body": json.dumps(body) if body is not None else "",
    }


logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def handle_errors(fn):
    """Wrap a Lambda handler: any unexpected exception becomes a logged 500 response.

    The traceback goes to CloudWatch; the client only sees a generic message.
    """

    @functools.wraps(fn)
    def wrapper(event, context):
        try:
            return fn(event, context)
        except Exception:
            logger.exception("Unhandled error")
            return create_response(500, {"error": "Internal server error"})

    return wrapper
