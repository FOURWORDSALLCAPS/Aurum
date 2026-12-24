"""Russian fiscal receipt imports and learned product→category mappings."""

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


class ReceiptImport(Base, TimestampMixin):
    """One successfully committed fiscal receipt — used to prevent double-import."""

    __tablename__ = "receipt_imports"
    __table_args__ = (
        UniqueConstraint("fn", "fd", "fp", name="uq_receipt_imports_fiscal"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # Fiscal identifiers from the QR / ФНС ticket.
    fn: Mapped[str] = mapped_column(String(32), nullable=False)
    fd: Mapped[str] = mapped_column(String(32), nullable=False)
    fp: Mapped[str] = mapped_column(String(32), nullable=False)

    merchant: Mapped[str | None] = mapped_column(String(255), nullable=True)
    receipt_date: Mapped[date_] = mapped_column(Date, nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    # How many expense transactions were created from line items.
    item_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    account: Mapped["Account"] = relationship()


class ProductCategoryRule(Base, TimestampMixin):
    """Learned mapping from a normalized product name to an expense category."""

    __tablename__ = "product_category_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    # lowercased, whitespace-collapsed product name from the receipt line.
    product_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    category_id: Mapped[int] = mapped_column(
        ForeignKey("categories.id", ondelete="CASCADE"), nullable=False
    )
    hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    last_used_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    category: Mapped["Category"] = relationship()
