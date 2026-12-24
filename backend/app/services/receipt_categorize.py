"""Suggest expense categories for Russian receipt line items."""

from __future__ import annotations

import re
from dataclasses import dataclass

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.category import Category
from app.models.enums import CategoryKind
from app.models.receipt import ProductCategoryRule
from app.services.category_aliases import (
    index_categories_with_aliases,
    resolve_category_id,
)

_WHITESPACE = re.compile(r"\s+")

# Keyword → preferred category name (matched against user's categories, RU or EN seed).
# Specific children first; EN seed / RU parent aliases as fallbacks so a clean
# EN seed DB still resolves (e.g. молоко → Groceries via «Продукты» alias).
# First matching keyword wins; order matters for overlapping terms.
KEYWORD_CATEGORY_HINTS: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
    (
        ("бензин", "аи-92", "аи-95", "аи-98", "дт ", "дизель"),
        ("Бензин", "Transportation"),
    ),
    (("штраф",), ("Штрафы",)),
    (
        ("молоко", "сыр", "кефир", "творог", "йогурт", "сметана", "ряженк"),
        ("Молочка", "Продукты", "Groceries"),
    ),
    (
        ("хлеб", "батон", "булк", "багет", "лаваш", "тесто", "мука"),
        ("Мучное", "Продукты", "Groceries"),
    ),
    (
        ("яблок", "банан", "апельсин", "груш", "виноград", "фрук"),
        ("Фрукты", "Продукты", "Groceries"),
    ),
    (
        ("огурц", "помидор", "картоф", "морков", "капуст", "лук ", "овощ"),
        ("Овощи", "Продукты", "Groceries"),
    ),
    (
        ("куриц", "говяд", "свинин", "фарш", "рыба", "филе", "стейк"),
        ("Мясо и рыба", "Продукты", "Groceries"),
    ),
    (
        ("шоколад", "конфет", "мармелад", "печенье", "торт", "пирожн", "мороженое"),
        ("Сладости", "Продукты", "Groceries"),
    ),
    (
        ("чипсы", "сухар", "снек", "кола", "пепси", "энергетик"),
        ("Вредности", "Продукты", "Groceries"),
    ),
    (
        ("пиво", "вино", "водка", "виски", "коньяк", "алкогол"),
        ("Алкоголь 18+", "Продукты", "Groceries"),
    ),
    (
        ("шампун", "мыло", "зубн", "паста", "гигиен", "проклад"),
        ("Гигиена", "Средства гигиены", "Shopping"),
    ),
    (
        ("порошок", "средство для мытья", "губка", "пакеты д/мусора"),
        ("Хозтовары", "Хозяйственные товары", "Shopping"),
    ),
    (
        ("лекар", "таблет", "аптек", "витамин", "спрей"),
        ("Лекарства", "Здоровье", "Health & Fitness"),
    ),
    (("зубн", "стомат"), ("Зубы", "Health & Fitness")),
    (
        ("корм", "whiskas", "royal canin", "для кошек", "для собак"),
        ("Корм", "Питомцы", "Shopping"),
    ),
    (("барбер", "стрижк", "парикмах"), ("Красота", "Барбершоп", "Shopping")),
    (("подарок", "открытк", "свечи и торт"), ("Подарки", "Shopping")),
    (
        ("чай", "кофе молот", "кофе зерн", "кофе раств"),
        ("Чай и кофе", "Продукты", "Groceries"),
    ),
    (
        ("кофе", "латте", "капучино", "американо", "обед", "завтрак", "суши", "ролл"),
        ("Кафе и рестораны", "Dining Out"),
    ),
    (
        (
            "интернет",
            "связь",
            "теле2",
            "мтс",
            "билайн",
            "мегафон",
            "подписк",
            "netflix",
            "spotify",
        ),
        ("Подписки", "Subscriptions"),
    ),
]


@dataclass(frozen=True)
class CategorySuggestion:
    item_index: int
    category_id: int | None
    source: str  # "rule" | "heuristic" | "none"


def normalize_product_key(name: str) -> str:
    return _WHITESPACE.sub(" ", name.strip().lower())


async def _expense_categories_by_name(session: AsyncSession) -> dict[str, int]:
    result = await session.execute(
        select(Category).where(Category.kind == CategoryKind.EXPENSE)
    )
    return index_categories_with_aliases((c.name, c.id) for c in result.scalars().all())


async def suggest_categories(
    session: AsyncSession,
    items: list[tuple[int, str]],
) -> list[CategorySuggestion]:
    """items: list of (index, product_name)."""
    keys = [(index, normalize_product_key(name)) for index, name in items]
    unique_keys = {key for _, key in keys if key}

    rules: dict[str, int] = {}
    if unique_keys:
        result = await session.execute(
            select(ProductCategoryRule).where(
                ProductCategoryRule.product_key.in_(unique_keys)
            )
        )
        for rule in result.scalars().all():
            rules[rule.product_key] = rule.category_id

    name_to_id = await _expense_categories_by_name(session)
    suggestions: list[CategorySuggestion] = []

    for index, key in keys:
        if key in rules:
            suggestions.append(
                CategorySuggestion(
                    item_index=index, category_id=rules[key], source="rule"
                )
            )
            continue

        matched_id: int | None = None
        for keywords, category_names in KEYWORD_CATEGORY_HINTS:
            if any(kw in key for kw in keywords):
                matched_id = resolve_category_id(name_to_id, *category_names)
                if matched_id is not None:
                    break

        if matched_id is not None:
            suggestions.append(
                CategorySuggestion(
                    item_index=index, category_id=matched_id, source="heuristic"
                )
            )
        else:
            suggestions.append(
                CategorySuggestion(item_index=index, category_id=None, source="none")
            )

    return suggestions


async def upsert_product_rule(
    session: AsyncSession, product_name: str, category_id: int
) -> None:
    key = normalize_product_key(product_name)
    if not key:
        return

    # Session uses autoflush=False — a second identical line on the same receipt
    # would otherwise INSERT another row with the same product_key and blow up
    # the unique constraint on commit. Reuse any pending rule already staged.
    for pending in session.new:
        if isinstance(pending, ProductCategoryRule) and pending.product_key == key:
            pending.category_id = category_id
            pending.hit_count = int(pending.hit_count or 0) + 1
            pending.last_used_at = datetime.now(timezone.utc)
            return

    result = await session.execute(
        select(ProductCategoryRule).where(ProductCategoryRule.product_key == key)
    )
    rule = result.scalar_one_or_none()
    if rule is None:
        session.add(
            ProductCategoryRule(
                product_key=key,
                category_id=category_id,
                hit_count=1,
            )
        )
        return
    rule.category_id = category_id
    rule.hit_count = int(rule.hit_count or 0) + 1
    rule.last_used_at = datetime.now(timezone.utc)
