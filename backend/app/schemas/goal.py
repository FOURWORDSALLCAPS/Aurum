from datetime import date as date_
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator


class GoalCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    target_amount: Decimal = Field(gt=0)
    target_date: date_ | None = None
    # Optional savings/investment account; null = tracker-only goal.
    linked_account_id: int | None = None


class GoalUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    target_amount: Decimal | None = Field(default=None, gt=0)
    target_date: date_ | None = None
    linked_account_id: int | None = None


class GoalContributionCreate(BaseModel):
    # Negative allowed — a withdrawal from the goal is still a contribution
    # to its running total, just in the other direction. Zero is pointless.
    amount: Decimal
    date: date_
    note: str | None = Field(default=None, max_length=200)
    # When true (and amount > 0), also create a transfer into the goal's
    # linked account from from_account_id.
    create_transfer: bool = False
    from_account_id: int | None = None

    @field_validator("amount")
    @classmethod
    def _reject_zero(cls, value: Decimal) -> Decimal:
        # Has to be a validator: pydantic has no "not equal" constraint, so
        # the Field(ne=0) this replaces was parsed as an unknown keyword,
        # stored as schema metadata, and never actually checked anything.
        if value == 0:
            raise ValueError("amount must not be zero")
        return value


class GoalRead(BaseModel):
    id: int
    name: str
    target_amount: Decimal
    target_date: date_ | None
    linked_account_id: int | None
    linked_account_name: str | None
    current_amount: Decimal
    remaining: Decimal
    percent: float
    is_reached: bool
