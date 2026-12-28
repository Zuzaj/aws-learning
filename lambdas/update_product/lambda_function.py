import json

from common.products import get_product, update_product
from common.responses import create_response, handle_errors


@handle_errors
def handler(event, context):
    product_id = (event.get("pathParameters") or {}).get("id")
    if not product_id:
        return create_response(400, {"error": "Product ID required"})

    try:
        product_data = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return create_response(400, {"error": "Invalid JSON"})

    if not get_product(product_id):
        return create_response(404, {"error": "Product not found"})

    return create_response(200, update_product(product_id, product_data))
