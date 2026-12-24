"""Savings goals: CRUD for the goal itself, plus a running current_amount —
the sum of all logged GoalContribution rows, computed on read rather than
stored, so it's never out of sync with the log.

A goal may optionally link to a savings/investment Account. Progress still
comes from the contribution sum (not the account balance); when a contribution
sets create_transfer, we also post a TRANSFER into that account and store
its id on the contribution."""

from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account
from app.models.enums import AccountType, ImportSource, TransactionType
from app.models.goal import Goal, GoalContribution
from app.models.transaction import Transaction
from app.schemas.goal import GoalContributionCreate, GoalCreate, GoalRead, GoalUpdate

_ALLOWED_LINKED_TYPES = (AccountType.SAVINGS, AccountType.INVESTMENT)

_SELECT_WITH_TOTAL = (
    select(
        Goal.id,
        Goal.name,
        Goal.target_amount,
        Goal.target_date,
        Goal.linked_account_id,
        Account.name.label("linked_account_name"),
        func.coalesce(func.sum(GoalContribution.amount), 0).label("current_amount"),
    )
    .outerjoin(GoalContribution, GoalContribution.goal_id == Goal.id)
    .outerjoin(Account, Account.id == Goal.linked_account_id)
    .group_by(
        Goal.id,
        Goal.name,
        Goal.target_amount,
        Goal.target_date,
        Goal.linked_account_id,
        Account.name,
        Goal.created_at,
    )
    .order_by(Goal.created_at)
)


def _to_read(row: Row) -> GoalRead:
    current = row.current_amount
    target = row.target_amount
    percent = float(current / target * 100) if target else 0.0
    return GoalRead(
        id=row.id,
        name=row.name,
        target_amount=target,
        target_date=row.target_date,
        linked_account_id=row.linked_account_id,
        linked_account_name=row.linked_account_name,
        current_amount=current,
        remaining=target - current,
        percent=percent,
        is_reached=current >= target,
    )


async def _read_one(session: AsyncSession, goal_id: int) -> GoalRead:
    row = (await session.execute(_SELECT_WITH_TOTAL.where(Goal.id == goal_id))).one()
    return _to_read(row)


async def _validate_linked_account(
    session: AsyncSession, account_id: int | None
) -> None:
    """Reject non-existent or non-savings/investment linked accounts."""
    if account_id is None:
        return
    account = await session.get(Account, account_id)
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")
    if account.type not in _ALLOWED_LINKED_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Linked account must be of type savings or investment",
        )


async def list_goals(session: AsyncSession) -> list[GoalRead]:
    rows = (await session.execute(_SELECT_WITH_TOTAL)).all()
    return [_to_read(row) for row in rows]


async def create_goal(session: AsyncSession, payload: GoalCreate) -> GoalRead:
    await _validate_linked_account(session, payload.linked_account_id)
    goal = Goal(
        name=payload.name,
        target_amount=payload.target_amount,
        target_date=payload.target_date,
        linked_account_id=payload.linked_account_id,
    )
    session.add(goal)
    await session.commit()
    return await _read_one(session, goal.id)


async def update_goal(
    session: AsyncSession, goal_id: int, payload: GoalUpdate
) -> GoalRead:
    goal = await session.get(Goal, goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    data = payload.model_dump(exclude_unset=True)
    if "linked_account_id" in data:
        await _validate_linked_account(session, data["linked_account_id"])
    for field, value in data.items():
        setattr(goal, field, value)
    await session.commit()
    return await _read_one(session, goal_id)


async def delete_goal(session: AsyncSession, goal_id: int) -> None:
    goal = await session.get(Goal, goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")
    await session.delete(goal)
    await session.commit()


async def add_contribution(
    session: AsyncSession, goal_id: int, payload: GoalContributionCreate
) -> GoalRead:
    goal = await session.get(Goal, goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")

    transaction_id: int | None = None
    if payload.create_transfer:
        # Transfer only for positive deposits; negative stays tracker-only.
        if payload.amount <= 0:
            raise HTTPException(
                status_code=400,
                detail="Transfer is only allowed for positive contributions",
            )
        if goal.linked_account_id is None:
            raise HTTPException(
                status_code=400,
                detail="Goal has no linked account; cannot create transfer",
            )
        if payload.from_account_id is None:
            raise HTTPException(
                status_code=400,
                detail="from_account_id is required when create_transfer is true",
            )
        if payload.from_account_id == goal.linked_account_id:
            raise HTTPException(
                status_code=400,
                detail="from_account_id must differ from the goal's linked account",
            )
        from_account = await session.get(Account, payload.from_account_id)
        if from_account is None:
            raise HTTPException(status_code=404, detail="Account not found")

        transfer = Transaction(
            account_id=payload.from_account_id,
            transfer_account_id=goal.linked_account_id,
            type=TransactionType.TRANSFER,
            amount=abs(payload.amount),
            description=payload.note or f"Goal: {goal.name}",
            date=payload.date,
            import_source=ImportSource.MANUAL,
        )
        session.add(transfer)
        await session.flush()
        transaction_id = transfer.id

    session.add(
        GoalContribution(
            goal_id=goal_id,
            amount=payload.amount,
            date=payload.date,
            note=payload.note,
            transaction_id=transaction_id,
        )
    )
    await session.commit()
    return await _read_one(session, goal_id)
