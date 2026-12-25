# In-memory catalog for now; swap for DynamoDB later without touching handlers.
PRODUCTS = {
    "prod_123": {"id": "prod_123", "name": "Wireless Headphones", "price": 199.99},
    "prod_456": {"id": "prod_456", "name": "USB-C Cable", "price": 12.99},
}


def get_product(product_id):
    return PRODUCTS.get(product_id)


def get_all_products():
    return list(PRODUCTS.values())
