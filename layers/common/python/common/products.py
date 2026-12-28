# In-memory catalog for now; swap for DynamoDB later without touching handlers.
PRODUCTS = {
    "prod_123": {"id": "prod_123", "name": "Wireless Headphones", "price": 199.99, "category": "Electronics"},
    "prod_456": {"id": "prod_456", "name": "USB-C Cable", "price": 12.99, "category": "Electronics"},
    "prod_789": {"id": "prod_789", "name": "Ceramic Mug", "price": 8.49, "category": "Home Goods"},
}


def get_product(product_id):
    return PRODUCTS.get(product_id)


def get_all_products():
    return list(PRODUCTS.values())


def get_products_by_category(category):
    """Products whose category matches, ignoring case (Electronics, Home Goods, ...)."""
    wanted = category.strip().lower()
    return [p for p in PRODUCTS.values() if p.get("category", "").lower() == wanted]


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
