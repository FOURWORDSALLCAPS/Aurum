"""Unit + integration tests for EN↔RU category alias resolution."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models.category import Category
from app.models.enums import CategoryKind
from app.services.bank_classify import resolve_or_create_bank_category
from app.services.category_aliases import (
    index_categories_with_aliases,
    normalize_category_key,
    resolve_category_id,
)
from app.services.receipt_categorize import suggest_categories


def test_normalize_category_key_strips_and_lowers() -> None:
    assert normalize_category_key("  Groceries  ") == "groceries"
    assert normalize_category_key("Продукты") == "продукты"


def test_resolve_alias_to_seed_id() -> None:
    name_to_id = index_categories_with_aliases(
        [
            ("Groceries", 10),
            ("Dining Out", 11),
            ("Shopping", 12),
            ("Salary", 20),
        ]
    )
    assert resolve_category_id(name_to_id, "Продукты") == 10
    assert resolve_category_id(name_to_id, "продукт") == 10
    assert resolve_category_id(name_to_id, "Кафе и рестораны") == 11
    assert resolve_category_id(name_to_id, "покупки") == 12
    assert resolve_category_id(name_to_id, "зарплата") == 20
    assert resolve_category_id(name_to_id, "Молочка", "Продукты", "Groceries") == 10
    assert resolve_category_id(name_to_id, "Missing") is None


def test_resolve_prefers_first_existing_candidate() -> None:
    name_to_id = index_categories_with_aliases(
        [
            ("Groceries", 10),
            ("Молочка", 99),
        ]
    )
    assert resolve_category_id(name_to_id, "Молочка", "Продукты", "Groceries") == 99
    assert resolve_category_id(name_to_id, "Продукты", "Groceries") == 10


def test_renamed_ru_category_still_aliases() -> None:
    """User renamed seed Groceries → Продукты; EN lookup still hits same id."""
    name_to_id = index_categories_with_aliases([("Продукты", 42)])
    assert resolve_category_id(name_to_id, "Groceries") == 42
    assert resolve_category_id(name_to_id, "продукты") == 42


def test_does_not_overwrite_distinct_same_group_names() -> None:
    name_to_id = index_categories_with_aliases(
        [
            ("Groceries", 10),
            ("Продукты", 77),
        ]
    )
    assert name_to_id["groceries"] == 10
    assert name_to_id["продукты"] == 77


@pytest.mark.asyncio
async def test_bank_classify_supermarket_hits_groceries(
    test_sessionmaker, categories
) -> None:
    groceries_id = categories["Groceries"]["id"]
    async with test_sessionmaker() as session:
        result = await session.execute(
            select(Category).where(Category.kind == CategoryKind.EXPENSE)
        )
        expense_names = index_categories_with_aliases(
            (c.name, c.id) for c in result.scalars().all()
        )
        cid, source = await resolve_or_create_bank_category(
            session, "Супермаркеты", expense_names
        )
        assert cid == groceries_id
        assert source == "bank_map"
        await session.rollback()


@pytest.mark.asyncio
async def test_bank_classify_does_not_duplicate_groceries(
    test_sessionmaker, categories
) -> None:
    groceries_id = categories["Groceries"]["id"]
    async with test_sessionmaker() as session:
        before = (
            (
                await session.execute(
                    select(Category).where(Category.kind == CategoryKind.EXPENSE)
                )
            )
            .scalars()
            .all()
        )
        before_count = len(before)
        expense_names = index_categories_with_aliases((c.name, c.id) for c in before)
        cid, source = await resolve_or_create_bank_category(
            session, "Супермаркет", expense_names
        )
        assert cid == groceries_id
        assert source == "bank_map"
        after_count = len(
            (
                await session.execute(
                    select(Category).where(Category.kind == CategoryKind.EXPENSE)
                )
            )
            .scalars()
            .all()
        )
        assert after_count == before_count
        await session.rollback()


@pytest.mark.asyncio
async def test_receipt_keyword_resolves_groceries(
    test_sessionmaker, categories
) -> None:
    groceries_id = categories["Groceries"]["id"]
    async with test_sessionmaker() as session:
        suggestions = await suggest_categories(session, [(0, "Молоко 3.2%")])
        assert len(suggestions) == 1
        assert suggestions[0].category_id == groceries_id
        assert suggestions[0].source == "heuristic"
