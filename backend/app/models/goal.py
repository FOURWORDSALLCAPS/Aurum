"""A savings goal, tracked by a manual contribution log (GoalContribution) —
same "you record it, we sum it" shape as Asset/AssetValuation, except
contributions are deltas added together, not point-in-time snapshots.

Optionally linked to a real savings/investment Account: progress still
comes from the contribution log (so manual edits stay coherent), while
`create_transfer` on a contribution can move money into that account and
store the resulting Transaction id on the contribution row.
"""

from datetime import date as date_

from sqlalchemy import Date, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin


class Goal(Base, TimestampMixin):
    __tablename__ = "goals"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    target_amount: Mapped[Numeric] = mapped_column(Numeric(14, 2), nullable=False)
    target_date: Mapped[date_ | None] = mapped_column(Date, nullable=True)
    # Optional real account (savings/investment only) — source of "real money"
    # behind the tracker; null means phantom tracker-only progress.
    linked_account_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True
    )

    contributions: Mapped[list["GoalContribution"]] = relationship(
        back_populates="goal",
        cascade="all, delete-orphan",
        order_by="GoalContribution.date",
    )
    linked_account: Mapped["Account | None"] = relationship(
        foreign_keys=[linked_account_id]
    )


class GoalContribution(Base):
    """One deposit (or, with a negative amount, a withdrawal) toward a goal.
    A goal's current amount is the sum of all its contributions.

    When the user opts in to create_transfer, transaction_id points at the
    TRANSFER row that moved money into (or would have moved from) the goal's
    linked account — null for tracker-only contributions."""

    __tablename__ = "goal_contributions"

    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(
        ForeignKey("goals.id", ondelete="CASCADE"), nullable=False
    )
    amount: Mapped[Numeric] = mapped_column(Numeric(14, 2), nullable=False)
    date: Mapped[date_] = mapped_column(Date, nullable=False)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # Transfer created for this contribution, if any; SET NULL if the tx is deleted.
    transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )

    goal: Mapped["Goal"] = relationship(back_populates="contributions")
    transaction: Mapped["Transaction | None"] = relationship(
        foreign_keys=[transaction_id]
    )
