"""add bank imports, merchant rules, and transaction import fields

Revision ID: b8c2e1f4a903
Revises: a1b2c3d4e5f6
Create Date: 2026-11-03
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b8c2e1f4a903"
down_revision: Union[str, None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "transactions",
        sa.Column("import_fingerprint", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "transactions",
        # Match SQLAlchemy Enum(..., native_enum=False) which persists member NAMES
        # (MANUAL/CSV/RECEIPT/BANK), same as transaction_type / account_type in this project.
        sa.Column(
            "import_source",
            sa.String(length=16),
            nullable=False,
            server_default="MANUAL",
        ),
    )
    op.create_index(
        "ix_transactions_import_fingerprint", "transactions", ["import_fingerprint"]
    )
    # Partial unique: many manual rows keep NULL fingerprint; bank/receipt rows must be unique.
    op.create_index(
        "uq_transactions_import_fingerprint",
        "transactions",
        ["import_fingerprint"],
        unique=True,
        postgresql_where=sa.text("import_fingerprint IS NOT NULL"),
    )

    op.create_table(
        "bank_imports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "account_id",
            sa.Integer(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("file_hash", sa.String(length=64), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=True),
        sa.Column("bank", sa.String(length=32), nullable=False, server_default="sber"),
        sa.Column("period_from", sa.Date(), nullable=True),
        sa.Column("period_to", sa.Date(), nullable=True),
        sa.Column("created_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("skipped_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    op.create_table(
        "merchant_category_rules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("merchant_key", sa.String(length=255), nullable=False, unique=True),
        sa.Column(
            "category_id",
            sa.Integer(),
            sa.ForeignKey("categories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("hit_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "last_used_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    op.create_table(
        "bank_product_mappings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bank", sa.String(length=32), nullable=False, server_default="sber"),
        sa.Column("product_key", sa.String(length=64), nullable=False),
        sa.Column(
            "account_id",
            sa.Integer(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("bank", "product_key", name="uq_bank_product_mappings_key"),
    )


def downgrade() -> None:
    op.drop_table("bank_product_mappings")
    op.drop_table("merchant_category_rules")
    op.drop_table("bank_imports")
    op.drop_index("uq_transactions_import_fingerprint", table_name="transactions")
    op.drop_index("ix_transactions_import_fingerprint", table_name="transactions")
    op.drop_column("transactions", "import_source")
    op.drop_column("transactions", "import_fingerprint")
