"""Bank statement import journal, merchant→category learning, and product→account links."""

from datetime import date as date_
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.mixins import TimestampMixin


class BankImport(Base, TimestampMixin):
    """One successfully committed bank statement upload (audit + period metadata)."""

    __tablename__ = "bank_imports"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    # SHA-256 of the uploaded file bytes — helps spot re-uploads of the same PDF.
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    bank: Mapped[str] = mapped_column(String(32), nullable=False, default="sber")
    period_from: Mapped[date_ | None] = mapped_column(Date, nullable=True)
    period_to: Mapped[date_ | None] = mapped_column(Date, nullable=True)
    # How many transaction rows were actually created (skips excluded).
    created_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    account: Mapped["Account"] = relationship()


class MerchantCategoryRule(Base, TimestampMixin):
    """Learned mapping from a normalized bank merchant/description key → category."""

    __tablename__ = "merchant_category_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    # lowercased, whitespace-collapsed merchant or description fragment.
    merchant_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    category_id: Mapped[int] = mapped_column(
        ForeignKey("categories.id", ondelete="CASCADE"), nullable=False
    )
    hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    last_used_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    category: Mapped["Category"] = relationship()


class BankProductMapping(Base, TimestampMixin):
    """Maps a bank product marker (e.g. card last-4) to an Aurum account."""

    __tablename__ = "bank_product_mappings"
    __table_args__ = (
        UniqueConstraint("bank", "product_key", name="uq_bank_product_mappings_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    bank: Mapped[str] = mapped_column(String(32), nullable=False, default="sber")
    # e.g. "card:1234" or "savings:counterpart"
    product_key: Mapped[str] = mapped_column(String(64), nullable=False)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )

    account: Mapped["Account"] = relationship()
