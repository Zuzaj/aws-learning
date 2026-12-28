# In-memory catalog for now; swap for DynamoDB later without touching handlers.
PRODUCTS = {
    "prod_123": {"id": "prod_123", "name": "Wireless Headphones", "price": 199.99},
    "prod_456": {"id": "prod_456", "name": "USB-C Cable", "price": 12.99},
}


def get_product(product_id):
    return PRODUCTS.get(product_id)


def get_all_products():
    return list(PRODUCTS.values())

def update_product(product_id, product_data):
    if product_id in PRODUCTS:
        PRODUCTS[product_id].update(product_data)
        return PRODUCTS[product_id]
    return None

def delete_product(product_id):
    if product_id in PRODUCTS:
        del PRODUCTS[product_id]
        return True
    return False

def create_product(product_data):
    new_id = f"prod_{len(PRODUCTS) + 1:03d}"
    product_data["id"] = new_id
    PRODUCTS[new_id] = product_data
    return product_data
