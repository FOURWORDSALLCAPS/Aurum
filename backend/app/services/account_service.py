"""Account CRUD, plus each account's live balance — summed from its
Transaction rows (income adds, expense subtracts, a transfer moves the
amount from the source account to the destination account) rather than
stored, the same "derive it, don't duplicate it" approach
net_worth_service.py uses for Cash.

Opening balance: only on create. If AccountCreate.opening_balance != 0,
we insert one income (positive) or expense (negative) Transaction with a
stable description "Opening balance" on opening_date (default today).
No opening_balance column on Account — balance stays derived. PATCH
(update_account) never creates or upserts an opening txn; the user edits
or deletes that transaction manually.
"""

from collections import defaultdict
from datetime import date
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account
from app.models.enums import ImportSource, TransactionType
from app.models.transaction import Transaction
from app.schemas.account import AccountCreate, AccountUpdate, AccountWithBalance

# Stable marker written on the opening Transaction.description — UI may
# localize the form label, but the stored string stays English so filters
# and upserts (if ever added) can match it reliably.
OPENING_BALANCE_DESCRIPTION = "Opening balance"


async def _account_balances(session: AsyncSession) -> dict[int, Decimal]:
    result = await session.execute(
        select(
            Transaction.type,
            Transaction.amount,
            Transaction.account_id,
            Transaction.transfer_account_id,
        )
    )
    balances: dict[int, Decimal] = defaultdict(Decimal)
    for tx_type, amount, account_id, transfer_account_id in result.all():
        if tx_type == TransactionType.INCOME:
            balances[account_id] += amount
        elif tx_type == TransactionType.EXPENSE:
            balances[account_id] -= amount
        elif tx_type == TransactionType.TRANSFER:
            balances[account_id] -= amount
            if transfer_account_id is not None:
                balances[transfer_account_id] += amount
    return balances


def _to_read(account: Account, balance: Decimal) -> AccountWithBalance:
    return AccountWithBalance(
        id=account.id,
        name=account.name,
        type=account.type,
        currency=account.currency,
        color=account.color,
        is_archived=account.is_archived,
        balance=balance,
    )


async def list_accounts(
    session: AsyncSession, include_archived: bool
) -> list[AccountWithBalance]:
    stmt = select(Account).order_by(Account.name)
    if not include_archived:
        stmt = stmt.where(Account.is_archived.is_(False))
    accounts = (await session.execute(stmt)).scalars().all()
    balances = await _account_balances(session)
    return [
        _to_read(account, balances.get(account.id, Decimal("0")))
        for account in accounts
    ]


async def create_account(
    session: AsyncSession, payload: AccountCreate
) -> AccountWithBalance:
    account = Account(
        **payload.model_dump(exclude={"opening_balance", "opening_date"}),
    )
    session.add(account)
    await session.flush()

    opening = payload.opening_balance
    if opening != 0:
        # Amount is always stored positive; type carries the sign (same as
        # every other Transaction). Same currency as the account — no FX.
        session.add(
            Transaction(
                account_id=account.id,
                type=TransactionType.INCOME if opening > 0 else TransactionType.EXPENSE,
                amount=abs(opening),
                description=OPENING_BALANCE_DESCRIPTION,
                date=payload.opening_date or date.today(),
                import_source=ImportSource.MANUAL,
            )
        )

    await session.commit()
    await session.refresh(account)
    balances = await _account_balances(session)
    return _to_read(account, balances.get(account.id, Decimal("0")))


async def update_account(
    session: AsyncSession, account_id: int, payload: AccountUpdate
) -> AccountWithBalance:
    account = await session.get(Account, account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(account, field, value)
    await session.commit()
    await session.refresh(account)
    balances = await _account_balances(session)
    return _to_read(account, balances.get(account.id, Decimal("0")))


async def delete_account(session: AsyncSession, account_id: int) -> None:
    account = await session.get(Account, account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")
    await session.delete(account)
    await session.commit()
