from datetime import date as date_
from decimal import Decimal

from pydantic import BaseModel


class CategorySpendingPoint(BaseModel):
    year: int
    month: int
    amount: Decimal


class CategoryPeriodTotals(BaseModel):
    """Comparable totals for the previous equal-length period."""

    start_date: date_ | None
    end_date: date_ | None
    total_amount: Decimal
    transaction_count: int
    average_per_month: Decimal


class CategorySpendingReport(BaseModel):
    category_id: int
    category_name: str
    category_color: str
    category_icon: str | None
    start_date: date_ | None
    end_date: date_ | None
    total_amount: Decimal
    transaction_count: int
    average_per_month: Decimal
    series: list[CategorySpendingPoint]
    previous: CategoryPeriodTotals | None = None


class CategoryRankingItem(BaseModel):
    category_id: int
    name: str
    color: str
    icon: str | None
    amount: Decimal
    percent: float
    transaction_count: int
    # Set only in compare mode: spend/income for the previous equal-length
    # period. Ranking rows are parent-level after subcategory rollup.
    previous_amount: Decimal | None = None


class CategoryRankingReport(BaseModel):
    start_date: date_ | None
    end_date: date_ | None
    total_amount: Decimal
    items: list[CategoryRankingItem]
    previous_start_date: date_ | None = None
    previous_end_date: date_ | None = None
    previous_total_amount: Decimal | None = None
