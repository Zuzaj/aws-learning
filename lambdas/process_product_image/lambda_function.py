"""Triggered by S3 (ObjectCreated under products/, *.jpg): links the new image to its product.

Not an API route, so no HTTP responses. Raising makes Lambda retry the event, so only
unexpected failures raise; a key we don't recognise or an unknown product is logged and skipped
(retrying those can never succeed).
"""
import logging
from urllib.parse import unquote_plus

from common import images_s3, products_db

logger = logging.getLogger()
logger.setLevel(logging.INFO)


def handler(event, context):
    linked = 0
    for record in event.get("Records", []):
        # S3 URL-encodes keys in notifications (spaces become +, = becomes %3D, ...)
        key = unquote_plus(record["s3"]["object"]["key"])

        parsed = images_s3.parse_image_key(key)
        if parsed is None:
            logger.warning("Ignoring unexpected object key %r", key)
            continue

        product_id, _image_type = parsed
        if products_db.add_product_image(product_id, key):
            linked += 1
            logger.info("Linked %s to product %s", key, product_id)
        else:
            logger.warning("No product %s for image %s", product_id, key)

    return {"linked": linked}
