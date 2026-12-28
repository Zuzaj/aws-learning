from common.products import delete_product, get_product
from common.responses import create_response, handle_errors


@handle_errors
def handler(event, context):
    product_id = (event.get("pathParameters") or {}).get("id")
    if not product_id:
        return create_response(400, {"error": "Product ID required"})

    if not get_product(product_id):
        return create_response(404, {"error": "Product not found"})

    delete_product(product_id)
    return create_response(204, None)
