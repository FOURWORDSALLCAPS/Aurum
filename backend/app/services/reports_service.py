"""Long-range spending reports — the analysis the month-scoped Dashboard
breakdown can't answer on its own: "how much did I spend on X this month,
and how much in total over N years" (single-category detail), and "which
categories cost the most over this whole period" (ranking, across all
categories of one kind at once, not just the current month).
"""
from datetime import date as date_
from datetime import timedelta
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import extract, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models.category import Category
from app.models.enums import CategoryKind, TransactionType
from app.models.transaction import Transaction
from app.schemas.reports import (
    CategoryPeriodTotals,
    CategoryRankingItem,
    CategoryRankingReport,
    CategorySpendingPoint,
    CategorySpendingReport,
)
from app.services.category_rollup import category_ids_with_children


def _next_month(year: int, month: int) -> tuple[int, int]:
    return (year + 1, 1) if month == 12 else (year, month + 1)


def previous_equal_period(
    start: date_ | None, end: date_ | None
) -> tuple[date_ | None, date_ | None]:
    """Shift a closed [start, end] window back by its own length.

    Returns (None, None) when either bound is missing (open-ended / all-time
    ranges have no well-defined previous window).
    """
    if start is None or end is None:
        return None, None
    length_days = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=length_days - 1)
    return prev_start, prev_end


async def _category_period_totals(
    session: AsyncSession,
    category_ids: list[int],
    start: date_,
    end: date_,
) -> CategoryPeriodTotals:
    rows_stmt = (
        select(
            func.coalesce(func.sum(Transaction.amount), 0).label("amount"),
            func.count(Transaction.id).label("cnt"),
        )
        .where(
            Transaction.category_id.in_(category_ids),
            Transaction.date >= start,
            Transaction.date <= end,
        )
    )
    amount, cnt = (await session.execute(rows_stmt)).one()
    total_amount = Decimal(amount)
    # Count calendar months in the window (same fill logic as the series).
    months = 0
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        months += 1
        year, month = _next_month(year, month)
    average = (total_amount / months).quantize(Decimal("0.01")) if months else Decimal("0")
    return CategoryPeriodTotals(
        start_date=start,
        end_date=end,
        total_amount=total_amount,
        transaction_count=int(cnt),
        average_per_month=average,
    )


async def get_category_spending_report(
    session: AsyncSession,
    category_id: int,
    start_date: date_ | None,
    end_date: date_ | None,
    compare: bool = False,
) -> CategorySpendingReport:
    category = await session.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found")

    category_ids = await category_ids_with_children(session, category)

    bounds_stmt = select(func.min(Transaction.date), func.max(Transaction.date)).where(
        Transaction.category_id.in_(category_ids)
    )
    if start_date:
        bounds_stmt = bounds_stmt.where(Transaction.date >= start_date)
    if end_date:
        bounds_stmt = bounds_stmt.where(Transaction.date <= end_date)
    min_date, max_date = (await session.execute(bounds_stmt)).one()

    effective_start = start_date or min_date
    effective_end = end_date or max_date

    empty = CategorySpendingReport(
        category_id=category.id,
        category_name=category.name,
        category_color=category.color,
        category_icon=category.icon,
        start_date=effective_start,
        end_date=effective_end,
        total_amount=Decimal("0"),
        transaction_count=0,
        average_per_month=Decimal("0"),
        series=[],
        previous=None,
    )
    if effective_start is None or effective_end is None:
        return empty

    rows_stmt = (
        select(
            extract("year", Transaction.date).label("year"),
            extract("month", Transaction.date).label("month"),
            func.sum(Transaction.amount).label("amount"),
            func.count(Transaction.id).label("cnt"),
        )
        .where(
            Transaction.category_id.in_(category_ids),
            Transaction.date >= effective_start,
            Transaction.date <= effective_end,
        )
        .group_by("year", "month")
    )
    rows = (await session.execute(rows_stmt)).all()
    by_month: dict[tuple[int, int], Decimal] = {(int(row.year), int(row.month)): row.amount for row in rows}
    total_amount = sum((row.amount for row in rows), Decimal("0"))
    total_count = sum(row.cnt for row in rows)

    series: list[CategorySpendingPoint] = []
    year, month = effective_start.year, effective_start.month
    while (year, month) <= (effective_end.year, effective_end.month):
        series.append(CategorySpendingPoint(year=year, month=month, amount=by_month.get((year, month), Decimal("0"))))
        year, month = _next_month(year, month)

    months_count = len(series)
    average_per_month = (total_amount / months_count).quantize(Decimal("0.01")) if months_count else Decimal("0")

    previous: CategoryPeriodTotals | None = None
    if compare:
        # Compare against the equal-length window before the *requested* range
        # (start_date/end_date), not the data-derived bounds — so "this year"
        # compares to the same span of last year even if data starts mid-year.
        cmp_start, cmp_end = previous_equal_period(
            start_date or effective_start, end_date or effective_end
        )
        if cmp_start is not None and cmp_end is not None:
            previous = await _category_period_totals(session, category_ids, cmp_start, cmp_end)

    return CategorySpendingReport(
        category_id=category.id,
        category_name=category.name,
        category_color=category.color,
        category_icon=category.icon,
        start_date=effective_start,
        end_date=effective_end,
        total_amount=total_amount,
        transaction_count=total_count,
        average_per_month=average_per_month,
        series=series,
        previous=previous,
    )


_KIND_TO_TRANSACTION_TYPE = {
    CategoryKind.EXPENSE: TransactionType.EXPENSE,
    CategoryKind.INCOME: TransactionType.INCOME,
}


async def _ranking_for_period(
    session: AsyncSession,
    kind: CategoryKind,
    start_date: date_ | None,
    end_date: date_ | None,
) -> tuple[Decimal, list[tuple]]:
    Parent = aliased(Category)
    effective_id = func.coalesce(Category.parent_id, Category.id)
    effective_name = func.coalesce(Parent.name, Category.name)
    effective_color = func.coalesce(Parent.color, Category.color)
    effective_icon = func.coalesce(Parent.icon, Category.icon)
    effective_sort = func.coalesce(Parent.sort_order, Category.sort_order)

    stmt = (
        select(
            effective_id.label("category_id"),
            effective_name.label("name"),
            effective_color.label("color"),
            effective_icon.label("icon"),
            func.sum(Transaction.amount).label("amount"),
            func.count(Transaction.id).label("cnt"),
        )
        .join(Category, Category.id == Transaction.category_id)
        .outerjoin(Parent, Parent.id == Category.parent_id)
        .where(Category.kind == kind, Transaction.type == _KIND_TO_TRANSACTION_TYPE[kind])
    )
    if start_date:
        stmt = stmt.where(Transaction.date >= start_date)
    if end_date:
        stmt = stmt.where(Transaction.date <= end_date)
    stmt = stmt.group_by(effective_id, effective_name, effective_color, effective_icon, effective_sort)
    stmt = stmt.order_by(func.sum(Transaction.amount).desc(), effective_sort)

    rows = (await session.execute(stmt)).all()
    total_amount = sum((row.amount for row in rows), Decimal("0"))
    return total_amount, rows


async def get_category_ranking_report(
    session: AsyncSession,
    kind: CategoryKind,
    start_date: date_ | None,
    end_date: date_ | None,
    compare: bool = False,
) -> CategoryRankingReport:
    """All categories of one kind, ranked by total spent/earned over an
    arbitrary period — "which category costs the most" across the whole
    range, unlike the month-scoped Dashboard breakdown or the
    single-category detail above."""
    total_amount, rows = await _ranking_for_period(session, kind, start_date, end_date)

    previous_amounts: dict[int, Decimal] = {}
    previous_total: Decimal | None = None
    prev_start: date_ | None = None
    prev_end: date_ | None = None
    if compare:
        prev_start, prev_end = previous_equal_period(start_date, end_date)
        if prev_start is not None and prev_end is not None:
            previous_total, prev_rows = await _ranking_for_period(session, kind, prev_start, prev_end)
            previous_amounts = {int(row.category_id): row.amount for row in prev_rows}

    def _percent(amount: Decimal) -> float:
        return float(amount / total_amount * 100) if total_amount else 0.0

    items = [
        CategoryRankingItem(
            category_id=cat_id,
            name=name,
            color=color,
            icon=icon,
            amount=amount,
            percent=_percent(amount),
            transaction_count=cnt,
            previous_amount=previous_amounts.get(int(cat_id)) if compare else None,
        )
        for cat_id, name, color, icon, amount, cnt in rows
    ]

    return CategoryRankingReport(
        start_date=start_date,
        end_date=end_date,
        total_amount=total_amount,
        items=items,
        previous_start_date=prev_start if compare else None,
        previous_end_date=prev_end if compare else None,
        previous_total_amount=previous_total if compare else None,
    )
