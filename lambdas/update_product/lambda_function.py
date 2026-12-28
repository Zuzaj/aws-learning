from common import products_db
from common.product_schema import parse_product_input
from common.request_utils import get_path_id, get_user_arn, parse_json_body
from common.response_utils import create_error_response, create_success_response, handle_errors


@handle_errors
def handler(event, context):
    product_id = get_path_id(event)
    if not product_id:
        return create_error_response(400, "Product id is required")

    product_input = parse_product_input(parse_json_body(event))

    # NotFoundError -> 404, stale `version` -> 409 (both mapped by @handle_errors)
    updated = products_db.update_product(
        product_id,
        product_input.model_dump(exclude={"version"}),
        get_user_arn(event),
        expected_version=product_input.version,
    )
    return create_success_response(200, updated)
