"""Net worth summary: cash + manual assets − credit-card liabilities;
investment accounts stay outside auto-cash.
"""

from datetime import date, timedelta
from decimal import Decimal

from httpx import AsyncClient

from tests.helpers import money, txn_payload as _txn


def _breakdown_by_key(body: dict) -> dict[str, dict]:
    return {item["key"]: item for item in body["breakdown"]}


async def test_empty_summary_is_zero_with_credit_cards_row(client: AsyncClient):
    resp = await client.get("/net-worth/summary", params={"range": "30d"})
    assert resp.status_code == 200
    body = resp.json()
    assert money(body["current"]) == 0
    by_key = _breakdown_by_key(body)
    assert "cash" in by_key
    assert "credit_cards" in by_key
    assert money(by_key["credit_cards"]["amount"]) == 0


async def test_cash_income_increases_current(
    client: AsyncClient, account_id, categories
):
    await client.post(
        "/transactions",
        json=_txn(
            account_id,
            type="income",
            amount="1500.00",
            category_id=categories["Salary"]["id"],
            date="2026-01-10",
        ),
    )

    resp = await client.get("/net-worth/summary", params={"range": "all"})
    body = resp.json()
    assert money(body["current"]) == Decimal("1500.00")
    assert money(_breakdown_by_key(body)["cash"]["amount"]) == Decimal("1500.00")


async def test_credit_card_expense_reduces_current_and_shows_liability(
    client: AsyncClient, account_id, categories
):
    await client.post(
        "/transactions",
        json=_txn(
            account_id,
            type="income",
            amount="2000.00",
            category_id=categories["Salary"]["id"],
            date="2026-01-01",
        ),
    )
    cc = await client.post(
        "/accounts", json={"name": "Visa", "type": "credit_card", "currency": "USD"}
    )
    cc_id = cc.json()["id"]
    await client.post(
        "/transactions",
        json=_txn(
            cc_id,
            type="expense",
            amount="400.00",
            category_id=categories["Groceries"]["id"],
            date="2026-01-15",
        ),
    )

    resp = await client.get("/net-worth/summary", params={"range": "all"})
    body = resp.json()
    # cash 2000 − CC debt 400 = 1600
    assert money(body["current"]) == Decimal("1600.00")
    by_key = _breakdown_by_key(body)
    assert money(by_key["cash"]["amount"]) == Decimal("2000.00")
    assert money(by_key["credit_cards"]["amount"]) == Decimal("400.00")
    # Percents of gross = cash + assets + liabilities = 2400
    assert abs(by_key["cash"]["percent"] - (2000 / 2400 * 100)) < 0.01
    assert abs(by_key["credit_cards"]["percent"] - (400 / 2400 * 100)) < 0.01


async def test_paying_credit_card_from_cash_keeps_net_worth_flat(
    client: AsyncClient, account_id, categories
):
    await client.post(
        "/transactions",
        json=_txn(
            account_id,
            type="income",
            amount="1000.00",
            category_id=categories["Salary"]["id"],
            date="2026-01-01",
        ),
    )
    cc = await client.post(
        "/accounts", json={"name": "Visa", "type": "credit_card", "currency": "USD"}
    )
    cc_id = cc.json()["id"]
    await client.post(
        "/transactions",
        json=_txn(
            cc_id,
            type="expense",
            amount="300.00",
            category_id=categories["Dining Out"]["id"],
            date="2026-01-05",
        ),
    )
    before = await client.get("/net-worth/summary", params={"range": "all"})
    assert money(before.json()["current"]) == Decimal("700.00")

    await client.post(
        "/transactions",
        json=_txn(
            account_id,
            type="transfer",
            amount="300.00",
            transfer_account_id=cc_id,
            date="2026-01-20",
        ),
    )
    after = await client.get("/net-worth/summary", params={"range": "all"})
    body = after.json()
    assert money(body["current"]) == Decimal("700.00")
    assert money(_breakdown_by_key(body)["credit_cards"]["amount"]) == 0
    assert money(_breakdown_by_key(body)["cash"]["amount"]) == Decimal("700.00")


async def test_investment_account_stays_out_of_auto_cash(
    client: AsyncClient, account_id, categories
):
    await client.post(
        "/transactions",
        json=_txn(
            account_id,
            type="income",
            amount="500.00",
            category_id=categories["Salary"]["id"],
            date="2026-01-01",
        ),
    )
    inv = await client.post(
        "/accounts", json={"name": "Brokerage", "type": "investment", "currency": "USD"}
    )
    inv_id = inv.json()["id"]
    # Income parked on an investment account must not inflate Cash / current
    # via auto-cash (investment stays outside CASH_ACCOUNT_TYPES).
    await client.post(
        "/transactions",
        json=_txn(
            inv_id,
            type="income",
            amount="9999.00",
            category_id=categories["Salary"]["id"],
            date="2026-01-02",
        ),
    )

    resp = await client.get("/net-worth/summary", params={"range": "all"})
    body = resp.json()
    assert money(body["current"]) == Decimal("500.00")
    assert money(_breakdown_by_key(body)["cash"]["amount"]) == Decimal("500.00")


async def test_manual_assets_plus_cc_debt(client: AsyncClient, account_id, categories):
    await client.post(
        "/transactions",
        json=_txn(
            account_id,
            type="income",
            amount="1000.00",
            category_id=categories["Salary"]["id"],
            date="2026-01-01",
        ),
    )
    asset = await client.post(
        "/assets",
        json={
            "name": "Apartment",
            "asset_class": "real_estate",
            "value": "100000.00",
            "as_of_date": "2026-01-01",
            "currency": "USD",
        },
    )
    assert asset.status_code == 201

    cc = await client.post(
        "/accounts", json={"name": "Visa", "type": "credit_card", "currency": "USD"}
    )
    cc_id = cc.json()["id"]
    await client.post(
        "/transactions",
        json=_txn(
            cc_id,
            type="expense",
            amount="2500.00",
            category_id=categories["Groceries"]["id"],
            date="2026-01-10",
        ),
    )

    resp = await client.get("/net-worth/summary", params={"range": "all"})
    body = resp.json()
    # 1000 cash + 100000 asset − 2500 CC = 98500
    assert money(body["current"]) == Decimal("98500.00")
    by_key = _breakdown_by_key(body)
    assert money(by_key["real_estate"]["amount"]) == Decimal("100000.00")
    assert money(by_key["credit_cards"]["amount"]) == Decimal("2500.00")


async def test_cc_debt_appears_in_historical_series(
    client: AsyncClient, account_id, categories
):
    today = date.today()
    day_income = (today - timedelta(days=10)).isoformat()
    day_cc = (today - timedelta(days=5)).isoformat()

    await client.post(
        "/transactions",
        json=_txn(
            account_id,
            type="income",
            amount="1000.00",
            category_id=categories["Salary"]["id"],
            date=day_income,
        ),
    )
    cc = await client.post(
        "/accounts", json={"name": "Visa", "type": "credit_card", "currency": "USD"}
    )
    cc_id = cc.json()["id"]
    await client.post(
        "/transactions",
        json=_txn(
            cc_id,
            type="expense",
            amount="200.00",
            category_id=categories["Groceries"]["id"],
            date=day_cc,
        ),
    )

    resp = await client.get("/net-worth/summary", params={"range": "30d"})
    body = resp.json()
    series = body["series"]
    assert series
    assert money(series[-1]["value"]) == Decimal("800.00")

    # Point on the day before the CC charge should still be full cash.
    pre_cc = next(
        p for p in series if p["date"] == (today - timedelta(days=6)).isoformat()
    )
    assert money(pre_cc["value"]) == Decimal("1000.00")
    on_cc = next(p for p in series if p["date"] == day_cc)
    assert money(on_cc["value"]) == Decimal("800.00")


async def test_overpay_on_credit_card_does_not_inflate_cash(
    client: AsyncClient, account_id, categories
):
    """Positive CC balance (overpay) is ignored for NW — only debt side counts."""
    await client.post(
        "/transactions",
        json=_txn(
            account_id,
            type="income",
            amount="500.00",
            category_id=categories["Salary"]["id"],
            date="2026-01-01",
        ),
    )
    cc = await client.post(
        "/accounts", json={"name": "Visa", "type": "credit_card", "currency": "USD"}
    )
    cc_id = cc.json()["id"]
    # Transfer into CC without prior debt → positive balance (overpay).
    await client.post(
        "/transactions",
        json=_txn(
            account_id,
            type="transfer",
            amount="100.00",
            transfer_account_id=cc_id,
            date="2026-01-05",
        ),
    )

    resp = await client.get("/net-worth/summary", params={"range": "all"})
    body = resp.json()
    # Cash dropped by 100; overpay does not add back — current = 400, CC debt = 0
    assert money(body["current"]) == Decimal("400.00")
    assert money(_breakdown_by_key(body)["credit_cards"]["amount"]) == 0
    assert money(_breakdown_by_key(body)["cash"]["amount"]) == Decimal("400.00")
