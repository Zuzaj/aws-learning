"""Input validation for product requests (Pydantic)."""
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic import ValidationError as PydanticValidationError

from common.errors import ValidationError

VALID_CATEGORIES = ["Electronics", "Audio", "Computers", "Accessories", "Home"]


class ProductInput(BaseModel):
    """Body of POST /products and PUT /products/{id} (PUT replaces all four fields)."""

    # unknown fields (id, created_by, ...) are ignored, never stored; text is trimmed first
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=200, description="Product title")
    category: str = Field(min_length=1, description="Product category")
    description: str = Field(min_length=1, max_length=1000, description="Product description")
    price: Decimal = Field(gt=0, max_digits=10, decimal_places=2, description="Product price")
    # Optional optimistic locking on PUT: send the version you read; a stale one gets a 409.
    version: int | None = Field(default=None, ge=1, description="Expected current version")

    @field_validator("category")
    @classmethod
    def category_must_be_valid(cls, v):
        if v not in VALID_CATEGORIES:
            raise ValueError(f"Invalid category: {v}. Must be one of {VALID_CATEGORIES}")
        return v


def parse_product_input(data):
    """Validate a decoded JSON body. Raises our ValidationError (-> 400) listing every problem."""
    try:
        return ProductInput(**data)
    except PydanticValidationError as e:
        problems = [
            f"{'.'.join(str(part) for part in err['loc']) or 'body'}: {err['msg'].removeprefix('Value error, ')}"
            for err in e.errors()
        ]
        raise ValidationError(f"Validation failed: {', '.join(problems)}") from None
    except TypeError:  # e.g. non-string keys can't be unpacked into keyword arguments
        raise ValidationError("Validation failed: body must be a JSON object") from None
