#!/usr/bin/env python3
"""Write the sample API Gateway events in events/ from the test event factory (tests/events.py).

The files are for `sam local invoke --event events/<name>.json`. They are generated so they
can never drift from what the tests send; a test fails if they do.
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.events import APIGatewayEvents as ev  # noqa: E402

NEW_PRODUCT = {
    "title": "Gaming Mouse", "category": "Electronics",
    "description": "Wired optical mouse, 16000 DPI", "price": 79.99,
}
UPDATED_PRODUCT = {
    "title": "Wireless Headphones (2nd gen)", "category": "Audio",
    "description": "Quieter and lighter", "price": 179.99,
}

# file name -> event. Ids match the sample products in scripts/local_dynamodb.py.
EVENTS = {
    "get-product": ev.get_product("prod_123"),
    "get-products": ev.get_products(),
    "get-products-by-category": ev.get_products("Electronics"),
    "create-product": ev.create_product(NEW_PRODUCT),
    "update-product": ev.update_product("prod_123", UPDATED_PRODUCT),
    "delete-product": ev.delete_product("prod_789"),
}


def main():
    out = ROOT / "events"
    out.mkdir(exist_ok=True)
    for name, event in EVENTS.items():
        (out / f"{name}.json").write_text(json.dumps(event, indent=2) + "\n")
    print(f"Wrote {len(EVENTS)} events to events/")


if __name__ == "__main__":
    main()
