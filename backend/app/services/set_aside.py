"""Net transfers into savings/investment accounts ("set aside").

P&L net (income − expense) and set aside are independent: moving money to a
savings account does not change the month's P&L, but it does increase set aside.
"""

from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import case, extract, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models.account import Account
from app.models.enums import AccountType, TransactionType
from app.models.transaction import Transaction

SET_ASIDE_ACCOUNT_TYPES = (AccountType.SAVINGS, AccountType.INVESTMENT)


def _set_aside_expr(src: Account, dest: Account):
    """SQL expression: +amount into set-aside accounts, −amount out of them."""
    into = case(
        (dest.type.in_(SET_ASIDE_ACCOUNT_TYPES), Transaction.amount),
        else_=0,
    )
    out_of = case(
        (src.type.in_(SET_ASIDE_ACCOUNT_TYPES), Transaction.amount),
        else_=0,
    )
    return into - out_of


async def get_set_aside(session: AsyncSession, start: date, end: date) -> Decimal:
    """Net set-aside for an inclusive date range."""
    Src = aliased(Account)
    Dest = aliased(Account)
    stmt = (
        select(func.coalesce(func.sum(_set_aside_expr(Src, Dest)), 0))
        .select_from(Transaction)
        .join(Src, Src.id == Transaction.account_id)
        .outerjoin(Dest, Dest.id == Transaction.transfer_account_id)
        .where(
            Transaction.type == TransactionType.TRANSFER,
            Transaction.date >= start,
            Transaction.date <= end,
        )
    )
    result = await session.execute(stmt)
    return Decimal(result.scalar_one())


async def get_set_aside_by_month(
    session: AsyncSession, start: date, end: date
) -> dict[tuple[int, int], Decimal]:
    """Net set-aside grouped by (year, month) for an inclusive date range."""
    Src = aliased(Account)
    Dest = aliased(Account)
    stmt = (
        select(
            extract("year", Transaction.date).label("year"),
            extract("month", Transaction.date).label("month"),
            func.coalesce(func.sum(_set_aside_expr(Src, Dest)), 0).label("amount"),
        )
        .select_from(Transaction)
        .join(Src, Src.id == Transaction.account_id)
        .outerjoin(Dest, Dest.id == Transaction.transfer_account_id)
        .where(
            Transaction.type == TransactionType.TRANSFER,
            Transaction.date >= start,
            Transaction.date <= end,
        )
        .group_by("year", "month")
    )
    rows = (await session.execute(stmt)).all()
    by_month: dict[tuple[int, int], Decimal] = defaultdict(lambda: Decimal("0"))
    for year, month, amount in rows:
        by_month[(int(year), int(month))] = Decimal(amount)
    return by_month
