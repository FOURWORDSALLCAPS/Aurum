"""Unit tests for proverkacheka payload normalization (no network)."""

from decimal import Decimal

import pytest

from app.services.proverkacheka import ProverkachekaError, normalize_ticket_payload
from app.services.receipt_categorize import normalize_product_key


def test_normalize_product_key_collapses_whitespace() -> None:
    assert normalize_product_key("  Молоко  3.2%  ") == "молоко 3.2%"


def test_normalize_ticket_with_kopeck_sums() -> None:
    payload = {
        "code": 1,
        "data": {
            "json": {
                "user": "Ашан",
                "dateTime": "2024-10-01T15:30:00",
                "totalSum": 12550,
                "fiscalDriveNumber": "9282440300682838",
                "fiscalDocumentNumber": "46534",
                "fiscalSign": "1273019065",
                "items": [
                    {"name": "Молоко", "sum": 8990, "quantity": 1},
                    {"name": "Хлеб", "sum": 3560, "quantity": 1},
                ],
            }
        },
    }
    receipt = normalize_ticket_payload(payload)
    assert receipt.merchant == "Ашан"
    assert receipt.total == Decimal("125.50")
    assert len(receipt.items) == 2
    assert receipt.items[0].amount == Decimal("89.90")
    assert receipt.fn == "9282440300682838"
    assert receipt.fd == "46534"
    assert receipt.fp == "1273019065"


def test_normalize_rejects_error_code() -> None:
    with pytest.raises(ProverkachekaError):
        normalize_ticket_payload({"code": 0, "data": "not found"})


@pytest.mark.asyncio
async def test_upsert_same_product_twice_in_one_session(test_sessionmaker) -> None:
    """Duplicate line items on one receipt must not violate product_key unique."""
    from sqlalchemy import select

    from app.models.category import Category
    from app.models.enums import CategoryKind
    from app.models.receipt import ProductCategoryRule
    from app.services.receipt_categorize import upsert_product_rule

    async with test_sessionmaker() as session:
        category = (
            await session.execute(
                select(Category).where(Category.kind == CategoryKind.EXPENSE).limit(1)
            )
        ).scalar_one()

        await upsert_product_rule(session, "Пиво Bud ст/б 0.44л", category.id)
        await upsert_product_rule(session, "Пиво Bud ст/б 0.44л", category.id)
        await session.commit()

        result = await session.execute(select(ProductCategoryRule))
        rules = list(result.scalars().all())
        matching = [r for r in rules if r.product_key == "пиво bud ст/б 0.44л"]
        assert len(matching) == 1
        assert matching[0].hit_count == 2
