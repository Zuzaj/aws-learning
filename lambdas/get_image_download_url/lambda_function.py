from common import images_s3
from common.request_utils import get_path_id, get_query_param
from common.response_utils import create_error_response, create_success_response, handle_errors


@handle_errors
def handler(event, context):
    product_id = get_path_id(event)
    if not product_id:
        return create_error_response(400, "Product id is required")

    # NotFoundError (-> 404) when that image was never uploaded
    return create_success_response(200, images_s3.create_download_url(product_id, get_query_param(event, "type")))
