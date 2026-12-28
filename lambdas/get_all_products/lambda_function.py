from common.products import get_all_products, get_products_by_category
from common.responses import create_response, handle_errors


@handle_errors
def handler(event, context):
    category = (event.get("queryStringParameters") or {}).get("category")

    if category:
        products = get_products_by_category(category)
    else:
        products = get_all_products()

    return create_response(200, products)
