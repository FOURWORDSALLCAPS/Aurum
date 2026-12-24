"""goal linked_account_id and contribution transaction_id

Revision ID: e4b7a2c9d015
Revises: c9d3f2a5b014
Create Date: 2026-11-04

Optional link from a savings goal to a real savings/investment account,
plus an optional pointer from a contribution to the transfer Transaction
created when the user chooses to move money for real.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e4b7a2c9d015"
down_revision: Union[str, None] = "c9d3f2a5b014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "goals",
        sa.Column("linked_account_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_goals_linked_account_id_accounts",
        "goals",
        "accounts",
        ["linked_account_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.add_column(
        "goal_contributions",
        sa.Column("transaction_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_goal_contributions_transaction_id_transactions",
        "goal_contributions",
        "transactions",
        ["transaction_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_goal_contributions_transaction_id_transactions",
        "goal_contributions",
        type_="foreignkey",
    )
    op.drop_column("goal_contributions", "transaction_id")

    op.drop_constraint(
        "fk_goals_linked_account_id_accounts", "goals", type_="foreignkey"
    )
    op.drop_column("goals", "linked_account_id")
