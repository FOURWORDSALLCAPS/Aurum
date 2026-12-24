"""Accounts: opening balance creates a dated income/expense transaction so
derived balance and NW cash history are honest from day one. Opening is
create-only — PATCH never adds a second opening row.
"""

from decimal import Decimal

from httpx import AsyncClient

from tests.helpers import money


async def test_create_account_without_opening_has_zero_balance(client: AsyncClient):
    resp = await client.post(
        "/accounts",
        json={"name": "Empty wallet", "type": "cash", "currency": "USD"},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert money(body["balance"]) == Decimal("0")

    txs = (await client.get("/transactions", params={"account_id": body["id"]})).json()
    assert txs["total"] == 0


async def test_create_account_with_opening_balance_sets_balance_and_txn(
    client: AsyncClient,
):
    resp = await client.post(
        "/accounts",
        json={
            "name": "Seeded checking",
            "type": "checking",
            "currency": "USD",
            "opening_balance": "1000.00",
            "opening_date": "2026-01-15",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    account_id = body["id"]
    assert money(body["balance"]) == Decimal("1000.00")

    # List endpoint agrees with the create response.
    listed = {a["id"]: a for a in (await client.get("/accounts")).json()}
    assert money(listed[account_id]["balance"]) == Decimal("1000.00")

    txs = (await client.get("/transactions", params={"account_id": account_id})).json()
    assert txs["total"] == 1
    txn = txs["items"][0]
    assert txn["type"] == "income"
    assert money(txn["amount"]) == Decimal("1000.00")
    assert txn["date"] == "2026-01-15"
    assert txn["description"] == "Opening balance"


async def test_create_account_with_negative_opening_creates_expense(
    client: AsyncClient,
):
    resp = await client.post(
        "/accounts",
        json={
            "name": "Overdrawn",
            "type": "checking",
            "currency": "USD",
            "opening_balance": "-250.50",
            "opening_date": "2026-02-01",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert money(body["balance"]) == Decimal("-250.50")

    txs = (await client.get("/transactions", params={"account_id": body["id"]})).json()
    assert txs["total"] == 1
    txn = txs["items"][0]
    assert txn["type"] == "expense"
    assert money(txn["amount"]) == Decimal("250.50")
    assert txn["date"] == "2026-02-01"
    assert txn["description"] == "Opening balance"


async def test_update_account_does_not_create_opening_txn(client: AsyncClient):
    created = await client.post(
        "/accounts",
        json={
            "name": "Editable",
            "type": "savings",
            "currency": "USD",
            "opening_balance": "100.00",
            "opening_date": "2026-03-01",
        },
    )
    assert created.status_code == 201
    account_id = created.json()["id"]

    # PATCH has no opening fields — renaming must not spawn another opening txn.
    patched = await client.patch(
        f"/accounts/{account_id}",
        json={"name": "Editable renamed"},
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "Editable renamed"
    assert money(patched.json()["balance"]) == Decimal("100.00")

    txs = (await client.get("/transactions", params={"account_id": account_id})).json()
    assert txs["total"] == 1
    assert txs["items"][0]["description"] == "Opening balance"
