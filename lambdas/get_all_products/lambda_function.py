from common.products import get_all_products
from common.responses import create_response

def handler(event, context):
    products = get_all_products()
    return create_response(200, products)