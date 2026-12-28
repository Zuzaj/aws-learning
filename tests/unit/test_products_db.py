"""Data-access layer against a fake DynamoDB (key schema + GSI like the real table)."""
import uuid
from decimal import Decimal

import pytest



# ---------- reads ----------

def test_get_product(products_db):
    assert products_db.get_product("prod_123")["title"] == "Wireless Headphones"


def test_get_product_missing_returns_none(products_db):
    assert products_db.get_product("nope") is None


def test_get_all_products(products_db):
    assert {p["id"] for p in products_db.get_all_products()} == {"prod_123", "prod_456", "prod_789"}


def test_get_products_by_category_uses_gsi(products_db):
    assert {p["id"] for p in products_db.get_products_by_category("Electronics")} == {"prod_123", "prod_456"}


def test_category_match_is_exact(products_db):
    assert products_db.get_products_by_category("electronics") == []
    assert products_db.get_products_by_category("Toys") == []


def test_reads_follow_pagination(products_db, monkeypatch):
    class PagedTable:
        def scan(self, **kwargs):
            if "ExclusiveStartKey" not in kwargs:
                return {"Items": [{"id": "a"}], "LastEvaluatedKey": {"id": "a"}}
            assert kwargs["ExclusiveStartKey"] == {"id": "a"}
            return {"Items": [{"id": "b"}]}

    monkeypatch.setattr(products_db, "get_table", lambda: PagedTable())
    assert [p["id"] for p in products_db.get_all_products()] == ["a", "b"]


# ---------- insert ----------

NEW = {"id": "11111111-2222-3333-4444-555555555555", "title": "Mouse", "category": "Electronics",
       "description": "Ergonomic", "price": Decimal("25.50")}


def test_insert_stores_item_with_audit_fields_and_version(products_db, table):
    p = products_db.insert_product(dict(NEW), "arn:aws:iam::123456789012:user/admin")
    assert p["id"] == NEW["id"]
    assert p["version"] == 1
    assert p["created_by"] == p["updated_by"] == "arn:aws:iam::123456789012:user/admin"
    assert p["created_at"] == p["updated_at"]
    assert table.get_item(Key={"id": NEW["id"]})["Item"] == p


def test_insert_defaults_user_to_unknown(products_db):
    assert products_db.insert_product(dict(NEW))["created_by"] == "unknown"


def test_insert_does_not_modify_the_callers_dict(products_db):
    item = dict(NEW)
    products_db.insert_product(item)
    assert "created_at" not in item


def test_inserted_product_shows_up_in_category_query(products_db):
    products_db.insert_product(dict(NEW))
    assert NEW["id"] in {x["id"] for x in products_db.get_products_by_category("Electronics")}


def test_insert_with_existing_id_is_a_conflict_and_keeps_the_original(products_db, errors):
    with pytest.raises(errors.ConflictError, match="prod_123 already exists"):
        products_db.insert_product({**NEW, "id": "prod_123"})
    assert products_db.get_product("prod_123")["title"] == "Wireless Headphones"


# ---------- update ----------

FULL = {"title": "Better Headphones", "category": "Audio", "description": "Even quieter", "price": Decimal("149.99")}


def test_update_replaces_the_given_fields(products_db):
    p = products_db.update_product("prod_123", dict(FULL), "arn:me")
    assert (p["title"], p["category"], p["description"], p["price"]) == (
        "Better Headphones", "Audio", "Even quieter", Decimal("149.99"))


def test_update_only_touches_the_given_fields(products_db):
    p = products_db.update_product("prod_123", {"price": Decimal("1.00")})
    assert p["title"] == "Wireless Headphones"
    assert p["description"] == "Noise cancelling"


def test_update_keeps_created_fields_and_bumps_updated_fields_and_version(products_db):
    p = products_db.update_product("prod_123", dict(FULL), "arn:me")
    assert p["created_at"] == "2024-01-01T00:00:00+00:00"
    assert p["created_by"] == "seed"
    assert p["updated_by"] == "arn:me"
    assert p["updated_at"] > "2024-01-01T00:00:00+00:00"
    assert p["version"] == 2


def test_update_works_on_items_written_before_versioning(products_db, table):
    table.put_item(Item={"id": "old", "title": "Old", "category": "Home", "price": Decimal("1")})
    assert products_db.update_product("old", {"title": "Older"})["version"] == 1


def test_update_can_move_product_between_categories(products_db):
    products_db.update_product("prod_456", {"category": "Home"})
    assert {p["id"] for p in products_db.get_products_by_category("Home")} == {"prod_456", "prod_789"}


def test_update_missing_product_is_not_found_and_creates_nothing(products_db, errors):
    with pytest.raises(errors.NotFoundError, match="nope does not exist"):
        products_db.update_product("nope", dict(FULL))
    assert products_db.get_product("nope") is None


# ---------- optimistic locking ----------

def test_update_with_matching_version_succeeds(products_db):
    assert products_db.update_product("prod_123", dict(FULL), expected_version=1)["version"] == 2


def test_update_with_stale_version_is_a_conflict_and_changes_nothing(products_db, errors):
    products_db.update_product("prod_123", {"price": Decimal("10")}, expected_version=1)  # now version 2
    with pytest.raises(errors.ConflictError, match="modified by another user"):
        products_db.update_product("prod_123", {"price": Decimal("20")}, expected_version=1)
    assert products_db.get_product("prod_123")["price"] == Decimal("10")


def test_lost_update_scenario_is_prevented(products_db, errors):
    """Two users read version 1; the second one to write must be rejected, not overwrite."""
    products_db.update_product("prod_123", {"price": Decimal("120")}, "user-a", expected_version=1)
    with pytest.raises(errors.ConflictError):
        products_db.update_product("prod_123", {"price": Decimal("150")}, "user-b", expected_version=1)
    assert products_db.get_product("prod_123")["price"] == Decimal("120")


def test_version_check_on_missing_product_is_not_found_not_conflict(products_db, errors):
    with pytest.raises(errors.NotFoundError):
        products_db.update_product("nope", dict(FULL), expected_version=1)


def test_update_without_version_is_last_write_wins(products_db):
    products_db.update_product("prod_123", {"price": Decimal("10")})
    assert products_db.update_product("prod_123", {"price": Decimal("20")})["price"] == Decimal("20")


# ---------- delete ----------

def test_delete(products_db):
    assert products_db.delete_product("prod_123") is True
    assert products_db.get_product("prod_123") is None


def test_delete_missing_returns_false(products_db):
    assert products_db.delete_product("nope") is False
