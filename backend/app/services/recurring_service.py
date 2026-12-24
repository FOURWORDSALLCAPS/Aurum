"""Recurring transaction templates: CRUD, plus "post now" / "skip period".

Posting is deliberately not a background job (see also insights_service.py's
docstring on scope): the schedule only advances when the user clicks Post or
Skip. A missed week never silently back-fills a pile of transactions.

Default post date is the template's next_due_date (not today), so the ledger
matches the bill period. Pass use_today=True for the legacy "dated today"
behaviour. Skip advances last_posted_date without creating a Transaction —
use it when the bank import (or a manual payment) already covered the period,
to avoid a double-post for the same due.
"""

import calendar
from datetime import date as date_
from datetime import timedelta
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.category import Category
from app.models.enums import CategoryKind, RecurringFrequency, TransactionType
from app.models.recurring import RecurringTransaction
from app.models.transaction import Transaction
from app.schemas.recurring import (
    RecurringTransactionCreate,
    RecurringTransactionRead,
    RecurringTransactionUpdate,
)

_EAGER = (
    selectinload(RecurringTransaction.account),
    selectinload(RecurringTransaction.category),
    selectinload(RecurringTransaction.transfer_account),
)

_TYPE_TO_CATEGORY_KIND = {
    TransactionType.INCOME: CategoryKind.INCOME,
    TransactionType.EXPENSE: CategoryKind.EXPENSE,
}

# Bank-import match window around next_due (± days).
_BANK_DUE_WINDOW_DAYS = 3


async def _ensure_category_matches_type(
    session: AsyncSession, category_id: int | None, transaction_type: TransactionType
) -> None:
    if category_id is None:
        return
    expected_kind = _TYPE_TO_CATEGORY_KIND.get(transaction_type)
    category = await session.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=400, detail="Category not found")
    if expected_kind is not None and category.kind != expected_kind:
        raise HTTPException(
            status_code=400,
            detail=f"Category '{category.name}' is a {category.kind.value} category and cannot be used for a {transaction_type.value} recurring transaction",
        )


def _advance(day: date_, frequency: RecurringFrequency) -> date_:
    if frequency == RecurringFrequency.WEEKLY:
        return day + timedelta(days=7)
    if frequency == RecurringFrequency.MONTHLY:
        year = day.year + (day.month // 12)
        month = day.month % 12 + 1
        clamped_day = min(day.day, calendar.monthrange(year, month)[1])
        return date_(year, month, clamped_day)
    # YEARLY — Feb 29 anchors fall back to Feb 28 in non-leap years.
    try:
        return day.replace(year=day.year + 1)
    except ValueError:
        return day.replace(year=day.year + 1, day=28)


def _next_due_date(recurring: RecurringTransaction) -> date_:
    if recurring.last_posted_date is None:
        return recurring.anchor_date
    return _advance(recurring.last_posted_date, recurring.frequency)


def _to_read(recurring: RecurringTransaction) -> RecurringTransactionRead:
    next_due = _next_due_date(recurring)
    today = date_.today()
    return RecurringTransactionRead(
        id=recurring.id,
        account_id=recurring.account_id,
        account_name=recurring.account.name,
        category_id=recurring.category_id,
        category_name=recurring.category.name if recurring.category else None,
        category_color=recurring.category.color if recurring.category else None,
        category_icon=recurring.category.icon if recurring.category else None,
        transfer_account_id=recurring.transfer_account_id,
        transfer_account_name=(
            recurring.transfer_account.name if recurring.transfer_account else None
        ),
        type=recurring.type,
        amount=recurring.amount,
        description=recurring.description,
        merchant=recurring.merchant,
        notes=recurring.notes,
        frequency=recurring.frequency,
        anchor_date=recurring.anchor_date,
        last_posted_date=recurring.last_posted_date,
        is_active=recurring.is_active,
        next_due_date=next_due,
        is_due=recurring.is_active and next_due <= today,
        days_until_due=(next_due - today).days,
    )


async def _get_or_404(session: AsyncSession, recurring_id: int) -> RecurringTransaction:
    result = await session.execute(
        select(RecurringTransaction)
        .options(*_EAGER)
        .where(RecurringTransaction.id == recurring_id)
    )
    recurring = result.scalar_one_or_none()
    if recurring is None:
        raise HTTPException(status_code=404, detail="Recurring transaction not found")
    return recurring


async def list_recurring(session: AsyncSession) -> list[RecurringTransactionRead]:
    result = await session.execute(
        select(RecurringTransaction).options(*_EAGER).order_by(RecurringTransaction.id)
    )
    return [_to_read(row) for row in result.scalars().all()]


async def create_recurring(
    session: AsyncSession, payload: RecurringTransactionCreate
) -> RecurringTransactionRead:
    await _ensure_category_matches_type(session, payload.category_id, payload.type)
    recurring = RecurringTransaction(**payload.model_dump())
    session.add(recurring)
    await session.commit()
    return _to_read(await _get_or_404(session, recurring.id))


async def update_recurring(
    session: AsyncSession, recurring_id: int, payload: RecurringTransactionUpdate
) -> RecurringTransactionRead:
    recurring = await _get_or_404(session, recurring_id)
    updates = payload.model_dump(exclude_unset=True)
    effective_type = updates.get("type", recurring.type)
    effective_category_id = updates.get("category_id", recurring.category_id)
    await _ensure_category_matches_type(session, effective_category_id, effective_type)
    for field, value in updates.items():
        setattr(recurring, field, value)
    await session.commit()
    return _to_read(await _get_or_404(session, recurring_id))


async def delete_recurring(session: AsyncSession, recurring_id: int) -> None:
    recurring = await session.get(RecurringTransaction, recurring_id)
    if recurring is None:
        raise HTTPException(status_code=404, detail="Recurring transaction not found")
    await session.delete(recurring)
    await session.commit()


async def post_recurring(
    session: AsyncSession, recurring_id: int, *, use_today: bool = False
) -> RecurringTransactionRead:
    """Create a real Transaction from the template and advance the schedule.

    Transaction.date defaults to next_due_date. With use_today=True the date is
    today (legacy). last_posted_date is set to that same posting date so the
    next due advances from the period that was actually booked.

    To avoid a second booking for the same period after a bank import already
    created the payment, use skip_recurring instead of posting again.
    """
    recurring = await _get_or_404(session, recurring_id)
    due = _next_due_date(recurring)
    post_date = date_.today() if use_today else due

    session.add(
        Transaction(
            account_id=recurring.account_id,
            category_id=recurring.category_id,
            transfer_account_id=recurring.transfer_account_id,
            type=recurring.type,
            amount=recurring.amount,
            description=recurring.description,
            merchant=recurring.merchant,
            notes=recurring.notes,
            date=post_date,
        )
    )
    # Anchor the schedule on the posted date (due or today), not always today.
    recurring.last_posted_date = post_date
    await session.commit()
    return _to_read(await _get_or_404(session, recurring_id))


async def skip_recurring(
    session: AsyncSession, recurring_id: int, *, commit: bool = True
) -> RecurringTransactionRead:
    """Advance the schedule past the current next_due without creating a Transaction.

    Sets last_posted_date to the due being skipped so _next_due_date moves forward.
    Only active templates can be skipped. Pass commit=False when the caller
    (e.g. bank import commit) owns the surrounding transaction.
    """
    recurring = await _get_or_404(session, recurring_id)
    if not recurring.is_active:
        raise HTTPException(
            status_code=400, detail="Cannot skip an inactive recurring transaction"
        )
    due = _next_due_date(recurring)
    recurring.last_posted_date = due
    if commit:
        await session.commit()
    else:
        await session.flush()
    return _to_read(await _get_or_404(session, recurring_id))


async def list_active_recurring(session: AsyncSession) -> list[RecurringTransaction]:
    result = await session.execute(
        select(RecurringTransaction).where(RecurringTransaction.is_active.is_(True))
    )
    return list(result.scalars().all())


def match_recurring_for_bank_op(
    templates: list[RecurringTransaction],
    *,
    account_id: int,
    amount: Decimal,
    txn_type: TransactionType,
    op_date: date_,
    description: str,
    already_matched: set[int] | None = None,
) -> RecurringTransaction | None:
    """Best-effort match of a bank operation to an active recurring template.

    Same account / amount / type, next_due within ±3 days of operation_date;
    prefers rows whose merchant/description overlaps the bank description.
    """
    used = already_matched or set()
    blob = description.lower()
    scored: list[tuple[int, RecurringTransaction]] = []

    for recurring in templates:
        if recurring.id in used:
            continue
        if recurring.account_id != account_id:
            continue
        if recurring.type != txn_type:
            continue
        if Decimal(recurring.amount) != amount:
            continue
        due = _next_due_date(recurring)
        if abs((due - op_date).days) > _BANK_DUE_WINDOW_DAYS:
            continue

        needle = (recurring.merchant or recurring.description or "").strip().lower()
        overlap = 0
        if needle:
            if needle[:8] in blob or needle in blob:
                overlap = 2
            elif any(token in blob for token in needle.split() if len(token) > 3):
                overlap = 1
        scored.append((overlap, recurring))

    if not scored:
        return None
    scored.sort(key=lambda item: (-item[0], item[1].id))
    return scored[0][1]
