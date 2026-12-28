import uuid

from common import products_db
from common.errors import ValidationError
from common.product_schema import parse_product_input
from common.request_utils import get_user_arn, parse_json_body
from common.response_utils import create_success_response, handle_errors


@handle_errors
def handler(event, context):
    raw = parse_json_body(event)

    # The server owns ids; refuse rather than silently ignore.
    if "id" in raw:
        raise ValidationError("Product id is not allowed")

    product = parse_product_input(raw).model_dump(exclude={"version"})  # version is set by the database layer
    product["id"] = str(uuid.uuid4())

    inserted = products_db.insert_product(product, get_user_arn(event))
    return create_success_response(201, inserted)
