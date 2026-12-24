from decimal import Decimal

from pydantic import BaseModel


class CategoryBreakdownItem(BaseModel):
    category_id: int | None
    name: str
    color: str
    icon: str | None
    amount: Decimal
    percent: float


class PeriodSnapshot(BaseModel):
    """Comparable slice of P&L + set aside for MoM / YoY deltas on the client."""

    real_income: Decimal
    spent: Decimal
    net: Decimal
    set_aside: Decimal


class DashboardSummary(BaseModel):
    year: int
    month: int
    real_income: Decimal
    spent: Decimal
    net: Decimal
    set_aside: Decimal
    transferred_out: Decimal
    savings_rate: float | None
    spending_by_category: list[CategoryBreakdownItem]
    income_by_category: list[CategoryBreakdownItem]
    previous_month: PeriodSnapshot | None
    same_month_last_year: PeriodSnapshot | None
