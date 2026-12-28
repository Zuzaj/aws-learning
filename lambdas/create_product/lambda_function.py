import json
from common.products import create_product
from common.responses import create_response, handle_errors


@handle_errors
def handler(event, context):
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return create_response(400, {"error": "Invalid JSON"})

    if not body.get("name"):
        return create_response(400, {"error": "name required"})

    return create_response(201, create_product(body))
