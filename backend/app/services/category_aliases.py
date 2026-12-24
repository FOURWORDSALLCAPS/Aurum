"""EN seed ↔ RU classifier category name aliases.

Seed data stays English (`db/seed.py`); Sber/receipt classifiers speak Russian.
This module bridges both without rewriting seed rows: index every DB category
name plus all known aliases that point at the same id, then resolve candidates
in order.
"""

from __future__ import annotations

from collections.abc import Iterable

# Each frozenset is one equivalence class: EN seed name + RU UI / classifier forms.
# Normalized with normalize_category_key before use. Do not put child-only labels
# like «бензин» into Transportation — those stay creatable under Shopping.
CATEGORY_ALIAS_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"groceries", "продукты", "продукт"}),
    frozenset({"dining out", "кафе и рестораны", "кафе"}),
    frozenset(
        {
            "housing & utilities",
            "жильё и коммуналка",
            "жилье и коммуналка",
            "коммуналка",
            "жкх",
        }
    ),
    frozenset({"transportation", "транспорт", "автомобиль"}),
    frozenset({"health & fitness", "здоровье и фитнес", "здоровье"}),
    frozenset({"shopping", "покупки"}),
    frozenset({"entertainment", "развлечения"}),
    frozenset({"subscriptions", "подписки"}),
    frozenset({"salary", "зарплата"}),
    frozenset({"freelance", "фриланс"}),
    frozenset({"investments", "инвестиции"}),
    frozenset({"gifts", "подарки"}),
    frozenset({"business income", "доход от бизнеса"}),
    frozenset({"rental income", "сдача недвижимости"}),
    frozenset({"benefits", "пособия и соцвыплаты"}),
    frozenset({"item sales", "продажа личных вещей"}),
    # «прочее» is also an expense catch-all created by bank_classify; income and
    # expense maps are built separately, so the alias only expands where a group
    # member already exists in that map.
    frozenset({"other income", "прочий доход", "прочее"}),
)


def normalize_category_key(name: str) -> str:
    return name.strip().lower()


def index_categories_with_aliases(
    categories: Iterable[tuple[str, int]],
) -> dict[str, int]:
    """Build name → id, indexing each real name plus every alias in its group.

    If the user already renamed a seed category to RU, the direct name matches;
    aliases still point at that same id so classifiers keep working.
    """
    name_to_id: dict[str, int] = {}
    for name, category_id in categories:
        key = normalize_category_key(name)
        if key:
            name_to_id[key] = category_id

    for group in CATEGORY_ALIAS_GROUPS:
        found_id: int | None = None
        for alias in group:
            if alias in name_to_id:
                found_id = name_to_id[alias]
                break
        if found_id is None:
            continue
        for alias in group:
            # Keep an existing distinct category if the user created both forms.
            name_to_id.setdefault(alias, found_id)

    return name_to_id


def resolve_category_id(name_to_id: dict[str, int], *candidates: str) -> int | None:
    """Return the first candidate that resolves in name_to_id (alias-aware)."""
    for name in candidates:
        if not name:
            continue
        category_id = name_to_id.get(normalize_category_key(name))
        if category_id is not None:
            return category_id
    return None
