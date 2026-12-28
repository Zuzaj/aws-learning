from common import products_db
from common.request_utils import get_query_param
from common.response_utils import create_success_response, handle_errors


@handle_errors
def handler(event, context):
    category = get_query_param(event, "category")

    if category:
        products = products_db.get_products_by_category(category)  # GSI query
    else:
        products = products_db.get_all_products()  # scan

    return create_success_response(200, products)
