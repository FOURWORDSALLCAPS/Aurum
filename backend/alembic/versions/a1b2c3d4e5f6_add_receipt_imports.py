"""add receipt imports and product category rules

Revision ID: a1b2c3d4e5f6
Revises: e91b6d3c5a04
Create Date: 2026-11-03 14:40:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, None] = "f6a4d8b2e017"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "receipt_imports",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("fn", sa.String(length=32), nullable=False),
        sa.Column("fd", sa.String(length=32), nullable=False),
        sa.Column("fp", sa.String(length=32), nullable=False),
        sa.Column("merchant", sa.String(length=255), nullable=True),
        sa.Column("receipt_date", sa.Date(), nullable=False),
        sa.Column("total", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("item_count", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("fn", "fd", "fp", name="uq_receipt_imports_fiscal"),
    )
    op.create_table(
        "product_category_rules",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("product_key", sa.String(length=255), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("hit_count", sa.Integer(), nullable=False),
        sa.Column(
            "last_used_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["category_id"], ["categories.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("product_key"),
    )


def downgrade() -> None:
    op.drop_table("product_category_rules")
    op.drop_table("receipt_imports")
