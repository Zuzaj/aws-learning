from common import products_db
from common.request_utils import get_path_id
from common.response_utils import create_error_response, create_success_response, handle_errors


@handle_errors
def handler(event, context):
    product_id = get_path_id(event)
    if not product_id:
        return create_error_response(400, "Product id is required")

    product = products_db.get_product(product_id)
    if not product:
        return create_error_response(404, "Product not found")

    return create_success_response(200, product)
