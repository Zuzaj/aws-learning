from decimal import Decimal

import pytest

VALID = {"title": "Mouse", "category": "Electronics", "description": "Ergonomic", "price": 25.5}


@pytest.fixture
def parse(products_db):
    import importlib
    return importlib.import_module("common.product_schema").parse_product_input


def test_valid_input_is_parsed_with_decimal_price(parse):
    p = parse(VALID)
    assert (p.title, p.category, p.description) == ("Mouse", "Electronics", "Ergonomic")
    assert p.price == Decimal("25.5") and isinstance(p.price, Decimal)
    assert p.version is None


@pytest.mark.parametrize("category", ["Electronics", "Audio", "Computers", "Accessories", "Home"])
def test_all_lesson_categories_are_valid(parse, category):
    assert parse({**VALID, "category": category}).category == category


def test_float_price_is_converted_exactly(parse):
    assert parse({**VALID, "price": 0.1}).price == Decimal("0.1")  # not 0.1000000000000000055...


def test_numeric_string_price_is_accepted(parse):
    assert parse({**VALID, "price": "12.99"}).price == Decimal("12.99")


def test_text_is_trimmed(parse):
    assert parse({**VALID, "title": "  Mouse  "}).title == "Mouse"


def test_unknown_fields_are_ignored_not_stored(parse):
    dumped = parse({**VALID, "created_by": "me", "is_admin": True}).model_dump()
    assert "created_by" not in dumped and "is_admin" not in dumped


@pytest.mark.parametrize("field,value,message", [
    ("title", "", "title"),
    ("title", "   ", "title"),
    ("title", "x" * 201, "title"),
    ("title", 5, "title"),
    ("category", "Toys", "Invalid category: Toys"),
    ("category", "electronics", "Invalid category"),  # case-sensitive, like the GSI
    ("category", "", "category"),
    ("description", "", "description"),
    ("description", "x" * 1001, "description"),
    ("price", 0, "price"),
    ("price", -10, "price"),
    ("price", "free", "price"),
    ("price", True, "price"),
    ("price", None, "price"),
    ("price", float("nan"), "price"),
    ("price", float("inf"), "price"),
    ("price", 1.005, "price"),  # more than 2 decimal places
    ("price", 12345678901, "price"),  # more than 10 digits
    ("version", 0, "version"),
    ("version", "abc", "version"),
])
def test_invalid_values_are_rejected_with_the_field_named(parse, errors, field, value, message):
    with pytest.raises(errors.ValidationError, match=f"Validation failed: .*{message}"):
        parse({**VALID, field: value})


@pytest.mark.parametrize("field", ["title", "category", "description", "price"])
def test_every_field_is_required(parse, errors, field):
    data = {k: v for k, v in VALID.items() if k != field}
    with pytest.raises(errors.ValidationError, match=f"{field}: Field required"):
        parse(data)


def test_all_problems_are_reported_together(parse, errors):
    with pytest.raises(errors.ValidationError) as e:
        parse({"title": "", "category": "InvalidCategory", "price": -10})
    msg = str(e.value)
    assert msg.startswith("Validation failed: ")
    for field in ("title", "category", "description", "price"):
        assert field in msg
    assert "Invalid category: InvalidCategory" in msg
    assert "Value error," not in msg  # pydantic's internal prefix is stripped
