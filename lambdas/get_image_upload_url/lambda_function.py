from common import images_s3, products_db
from common.request_utils import get_path_id, get_query_param
from common.response_utils import create_error_response, create_success_response, handle_errors


@handle_errors
def handler(event, context):
    product_id = get_path_id(event)
    if not product_id:
        return create_error_response(400, "Product id is required")
    image_type = get_query_param(event, "type")

    images_s3.image_key(product_id, image_type)  # bad `type` -> 400, before any lookup
    if not products_db.get_product(product_id):  # a product must exist before it gets images
        return create_error_response(404, "Product not found")

    return create_success_response(200, images_s3.create_upload_url(product_id, image_type))
