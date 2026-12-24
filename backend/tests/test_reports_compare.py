"""Reports compare mode: equal-length previous window metrics."""
from datetime import date
from decimal import Decimal

from httpx import AsyncClient

from app.services.reports_service import previous_equal_period
from tests.helpers import money, txn_payload


def test_previous_equal_period_shifts_closed_window():
    assert previous_equal_period(date(2026, 1, 1), date(2026, 12, 31)) == (
        date(2025, 1, 1),
        date(2025, 12, 31),
    )
    assert previous_equal_period(None, date(2026, 1, 1)) == (None, None)


async def test_category_ranking_compare_attaches_previous_amounts(
    client: AsyncClient, account_id, categories
):
    groceries = categories["Groceries"]["id"]
    await client.post(
        "/transactions",
        json=txn_payload(account_id, amount="100.00", category_id=groceries, date="2025-06-01"),
    )
    await client.post(
        "/transactions",
        json=txn_payload(account_id, amount="250.00", category_id=groceries, date="2026-06-01"),
    )

    resp = await client.get(
        "/reports/category-ranking",
        params={
            "kind": "expense",
            "start_date": "2026-01-01",
            "end_date": "2026-12-31",
            "compare": "true",
        },
    )
    body = resp.json()
    assert money(body["previous_total_amount"]) == Decimal("100.00")
    item = next(row for row in body["items"] if row["category_id"] == groceries)
    assert money(item["amount"]) == Decimal("250.00")
    assert money(item["previous_amount"]) == Decimal("100.00")


async def test_category_spending_compare_includes_previous_block(
    client: AsyncClient, account_id, categories
):
    groceries = categories["Groceries"]["id"]
    await client.post(
        "/transactions",
        json=txn_payload(account_id, amount="40.00", category_id=groceries, date="2025-03-10"),
    )
    await client.post(
        "/transactions",
        json=txn_payload(account_id, amount="90.00", category_id=groceries, date="2026-03-10"),
    )

    resp = await client.get(
        "/reports/category-spending",
        params={
            "category_id": groceries,
            "start_date": "2026-01-01",
            "end_date": "2026-12-31",
            "compare": "true",
        },
    )
    previous = resp.json()["previous"]
    assert previous is not None
    assert previous["start_date"] == "2025-01-01"
    assert previous["end_date"] == "2025-12-31"
    assert money(previous["total_amount"]) == Decimal("40.00")
