"""Spend/income per top-level category — shared by dashboard_service's
breakdown and reports_service's category ranking, the two places that both
roll a subcategory's amount up into its parent (coalesce(parent_id, id)).
"""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date as date_
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.category import Category
from app.models.enums import TransactionType
from app.models.transaction import Transaction


@dataclass
class CategoryRollupChildItem:
    """One leaf category's share of its parent's total — a real
    subcategory, or the parent category itself when some of the spend was
    filed directly under it with no more specific subcategory (category_id
    equals the enclosing CategoryRollupItem.category_id in that case)."""

    category_id: int
    name: str
    color: str
    icon: str | None
    amount: Decimal


@dataclass
class CategoryRollupItem:
    category_id: int
    name: str
    color: str
    icon: str | None
    sort_order: int
    amount: Decimal
    transaction_count: int
    # Populated only when more than one distinct category actually fed this
    # total (a subcategory, or a direct-to-parent line, or several of
    # either). A single-source category (the common case, no subcategories
    # involved) leaves this empty rather than showing a redundant one-item
    # breakdown of itself.
    children: list[CategoryRollupChildItem] = field(default_factory=list)


async def raw_category_contributions(
    session: AsyncSession,
    *,
    transaction_type: TransactionType,
    start_date: date_ | None,
    end_date: date_ | None,
) -> list[tuple[int, int, Decimal]]:
    """(transaction_id, category_id, amount) for every categorized
    transaction of this type/date-range."""
    stmt = select(Transaction.id, Transaction.category_id, Transaction.amount).where(
        Transaction.type == transaction_type, Transaction.category_id.is_not(None)
    )
    if start_date is not None:
        stmt = stmt.where(Transaction.date >= start_date)
    if end_date is not None:
        stmt = stmt.where(Transaction.date <= end_date)

    rows = (await session.execute(stmt)).all()
    return [(r[0], r[1], r[2]) for r in rows]


async def rollup_spending_by_top_level_category(
    session: AsyncSession,
    *,
    transaction_type: TransactionType,
    start_date: date_ | None = None,
    end_date: date_ | None = None,
) -> list[CategoryRollupItem]:
    """Every top-level category's total for the period, sorted by amount
    desc (category sort_order as tiebreak — same order the SQL-only version
    used to produce)."""
    contributions = await raw_category_contributions(
        session, transaction_type=transaction_type, start_date=start_date, end_date=end_date
    )
    if not contributions:
        return []

    categories_by_id = {c.id: c for c in (await session.execute(select(Category))).scalars().all()}

    amount_by_effective: dict[int, Decimal] = defaultdict(Decimal)
    txn_ids_by_effective: dict[int, set[int]] = defaultdict(set)
    # effective (top-level) category id -> {actual leaf category_id: amount}
    # — the leaf is the same as the effective id when a contribution was
    # filed directly on the parent, and a genuine child id otherwise.
    amount_by_leaf: dict[int, dict[int, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    for transaction_id, category_id, amount in contributions:
        category = categories_by_id.get(category_id)
        effective_id = category.parent_id if category and category.parent_id is not None else category_id
        amount_by_effective[effective_id] += amount
        amount_by_leaf[effective_id][category_id] += amount
        txn_ids_by_effective[effective_id].add(transaction_id)

    items: list[CategoryRollupItem] = []
    for effective_id, amount in amount_by_effective.items():
        category = categories_by_id.get(effective_id)
        leaf_amounts = amount_by_leaf[effective_id]
        children: list[CategoryRollupChildItem] = []
        if len(leaf_amounts) > 1:
            for leaf_id, leaf_amount in sorted(leaf_amounts.items(), key=lambda pair: -pair[1]):
                leaf_category = categories_by_id.get(leaf_id)
                children.append(
                    CategoryRollupChildItem(
                        category_id=leaf_id,
                        name=leaf_category.name if leaf_category else "?",
                        color=leaf_category.color if leaf_category else "#898781",
                        icon=leaf_category.icon if leaf_category else None,
                        amount=leaf_amount,
                    )
                )
        items.append(
            CategoryRollupItem(
                category_id=effective_id,
                name=category.name if category else "?",
                color=category.color if category else "#898781",
                icon=category.icon if category else None,
                sort_order=category.sort_order if category else 0,
                amount=amount,
                transaction_count=len(txn_ids_by_effective[effective_id]),
                children=children,
            )
        )
    items.sort(key=lambda item: (-item.amount, item.sort_order))
    return items
