"""fix import_source to uppercase enum names

Revision ID: c9d3f2a5b014
Revises: b8c2e1f4a903
Create Date: 2026-11-03

SQLAlchemy Enum(native_enum=False) in this project stores member NAMES
(MANUAL, not manual). The previous migration defaulted lowercase values.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c9d3f2a5b014"
down_revision: Union[str, None] = "b8c2e1f4a903"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE transactions
            SET import_source = UPPER(import_source)
            WHERE import_source IS NOT NULL
              AND import_source <> UPPER(import_source)
            """
        )
    )
    op.alter_column(
        "transactions",
        "import_source",
        server_default="MANUAL",
        existing_type=sa.String(length=16),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE transactions
            SET import_source = LOWER(import_source)
            WHERE import_source IS NOT NULL
              AND import_source <> LOWER(import_source)
            """
        )
    )
    op.alter_column(
        "transactions",
        "import_source",
        server_default="manual",
        existing_type=sa.String(length=16),
        existing_nullable=False,
    )
