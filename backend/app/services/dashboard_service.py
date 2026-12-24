"""Aggregation logic behind the Overview dashboard."""
import calendar
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models.category import Category
from app.models.enums import TransactionType
from app.models.transaction import Transaction
from app.schemas.dashboard import CategoryBreakdownItem, DashboardSummary, PeriodSnapshot
from app.services.set_aside import get_set_aside

# Categorical slots are capped at 8 (dataviz skill: a 9th series folds into "Other",
# never a generated hue) — this is also the exact size of the default category set.
MAX_CHART_SLICES = 8
OTHER_SLICE_COLOR = "#898781"  # muted ink, reserved for the non-categorical rollup


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def _prev_month(year: int, month: int) -> tuple[int, int]:
    return (year - 1, 12) if month == 1 else (year, month - 1)


def _savings_rate(income: Decimal, net: Decimal) -> float | None:
    if income == 0:
        return None
    return float(net / income * 100)


async def _period_totals(
    session: AsyncSession, start: date, end: date
) -> tuple[Decimal, Decimal, Decimal, Decimal, bool]:
    """Return income, spent, transferred_out, set_aside, and whether any tx exists."""
    totals_stmt = (
        select(Transaction.type, func.coalesce(func.sum(Transaction.amount), 0))
        .where(Transaction.date >= start, Transaction.date <= end)
        .group_by(Transaction.type)
    )
    totals_result = await session.execute(totals_stmt)
    totals: dict[TransactionType, Decimal] = {row[0]: row[1] for row in totals_result.all()}

    real_income = totals.get(TransactionType.INCOME, Decimal("0"))
    spent = totals.get(TransactionType.EXPENSE, Decimal("0"))
    transferred_out = totals.get(TransactionType.TRANSFER, Decimal("0"))
    set_aside = await get_set_aside(session, start, end)
    has_data = bool(totals) or set_aside != 0
    return real_income, spent, transferred_out, set_aside, has_data


async def _period_snapshot(
    session: AsyncSession, year: int, month: int
) -> PeriodSnapshot | None:
    """Comparable snapshot, or None when the month has no activity at all."""
    start, end = _month_bounds(year, month)
    real_income, spent, _transferred, set_aside, has_data = await _period_totals(session, start, end)
    if not has_data:
        return None
    return PeriodSnapshot(
        real_income=real_income,
        spent=spent,
        net=real_income - spent,
        set_aside=set_aside,
    )


async def _category_breakdown(
    session: AsyncSession,
    start: date,
    end: date,
    tx_type: TransactionType,
    total_for_percent: Decimal,
) -> list[CategoryBreakdownItem]:
    # A subcategory's amount rolls up into its parent's slice — Parent is a
    # self-join to resolve each transaction's *top-level* category, falling
    # back to the transaction's own category when it has no parent.
    Parent = aliased(Category)
    effective_id = func.coalesce(Category.parent_id, Category.id)
    effective_name = func.coalesce(Parent.name, Category.name)
    effective_color = func.coalesce(Parent.color, Category.color)
    effective_icon = func.coalesce(Parent.icon, Category.icon)
    effective_sort = func.coalesce(Parent.sort_order, Category.sort_order)

    breakdown_stmt = (
        select(
            effective_id.label("category_id"),
            effective_name.label("name"),
            effective_color.label("color"),
            effective_icon.label("icon"),
            func.coalesce(func.sum(Transaction.amount), 0).label("amount"),
        )
        .join(Category, Category.id == Transaction.category_id)
        .outerjoin(Parent, Parent.id == Category.parent_id)
        .where(
            Transaction.date >= start,
            Transaction.date <= end,
            Transaction.type == tx_type,
        )
        .group_by(effective_id, effective_name, effective_color, effective_icon, effective_sort)
        .order_by(func.sum(Transaction.amount).desc(), effective_sort)
    )
    rows = (await session.execute(breakdown_stmt)).all()
    top_rows, rest_rows = rows[:MAX_CHART_SLICES], rows[MAX_CHART_SLICES:]

    def _percent(amount: Decimal) -> float:
        return float(amount / total_for_percent * 100) if total_for_percent else 0.0

    items = [
        CategoryBreakdownItem(
            category_id=cat_id, name=name, color=color, icon=icon, amount=amount, percent=_percent(amount)
        )
        for cat_id, name, color, icon, amount in top_rows
    ]

    if rest_rows:
        other_amount = sum((row.amount for row in rest_rows), Decimal("0"))
        items.append(
            CategoryBreakdownItem(
                category_id=None,
                name="Other",
                color=OTHER_SLICE_COLOR,
                icon="more-horizontal",
                amount=other_amount,
                percent=_percent(other_amount),
            )
        )
    return items


async def get_dashboard_summary(session: AsyncSession, year: int, month: int) -> DashboardSummary:
    start, end = _month_bounds(year, month)
    real_income, spent, transferred_out, set_aside, _ = await _period_totals(session, start, end)
    net = real_income - spent

    spending_by_category = await _category_breakdown(
        session, start, end, TransactionType.EXPENSE, spent
    )
    income_by_category = await _category_breakdown(
        session, start, end, TransactionType.INCOME, real_income
    )

    prev_y, prev_m = _prev_month(year, month)
    previous_month = await _period_snapshot(session, prev_y, prev_m)
    same_month_last_year = await _period_snapshot(session, year - 1, month)

    return DashboardSummary(
        year=year,
        month=month,
        real_income=real_income,
        spent=spent,
        net=net,
        set_aside=set_aside,
        transferred_out=transferred_out,
        savings_rate=_savings_rate(real_income, net),
        spending_by_category=spending_by_category,
        income_by_category=income_by_category,
        previous_month=previous_month,
        same_month_last_year=same_month_last_year,
    )
