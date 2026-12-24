"""Shared parent←children category id expansion — same rollup as Dashboard
breakdown and Reports: a top-level category folds in its subcategories;
a subcategory picked directly is just itself.
"""

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.category import Category


async def category_ids_with_children(
    session: AsyncSession, category: Category | int
) -> list[int]:
    """Return [id] + child ids when `category` is top-level; otherwise [id]."""
    if isinstance(category, int):
        loaded = await session.get(Category, category)
        if loaded is None:
            return [category]
        category = loaded

    # A top-level category's own report folds in its subcategories' spending
    # too (same rollup as the Dashboard breakdown); a subcategory picked
    # directly shows just its own transactions — there's nothing beneath it.
    category_ids: list[int] = [category.id]
    if category.parent_id is None:
        child_ids = (
            (
                await session.execute(
                    select(Category.id).where(Category.parent_id == category.id)
                )
            )
            .scalars()
            .all()
        )
        category_ids.extend(child_ids)
    return category_ids


async def expand_category_ids(
    session: AsyncSession, category_ids: Iterable[int]
) -> set[int]:
    """Batch-expand a set of category ids with children of any top-level ones."""
    ids = list(dict.fromkeys(category_ids))
    if not ids:
        return set()

    categories = (
        (await session.execute(select(Category).where(Category.id.in_(ids))))
        .scalars()
        .all()
    )
    by_id = {c.id: c for c in categories}

    expanded: set[int] = set(ids)
    top_level_ids = [
        cid
        for cid in ids
        if (cat := by_id.get(cid)) is not None and cat.parent_id is None
    ]
    if top_level_ids:
        child_ids = (
            (
                await session.execute(
                    select(Category.id).where(Category.parent_id.in_(top_level_ids))
                )
            )
            .scalars()
            .all()
        )
        expanded.update(child_ids)
    return expanded
