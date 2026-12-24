"""Goals: linked savings/investment account, tracker-only contributions,
and optional create_transfer that posts a TRANSFER and stores transaction_id.
"""

from decimal import Decimal

from httpx import AsyncClient

from tests.helpers import money


async def test_create_goal_without_link_is_tracker(client: AsyncClient):
    resp = await client.post(
        "/goals",
        json={"name": "Vacation", "target_amount": "1000.00", "target_date": None},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["linked_account_id"] is None
    assert body["linked_account_name"] is None
    assert money(body["current_amount"]) == 0


async def test_create_goal_rejects_non_savings_link(
    client: AsyncClient, account_id: int
):
    # Seeded default account is checking — not allowed as a linked account.
    resp = await client.post(
        "/goals",
        json={
            "name": "Bad link",
            "target_amount": "500.00",
            "linked_account_id": account_id,
        },
    )
    assert resp.status_code == 400


async def test_create_goal_with_savings_link(client: AsyncClient):
    savings = await client.post(
        "/accounts", json={"name": "Emergency", "type": "savings"}
    )
    assert savings.status_code == 201
    savings_id = savings.json()["id"]

    resp = await client.post(
        "/goals",
        json={
            "name": "Emergency fund",
            "target_amount": "5000.00",
            "linked_account_id": savings_id,
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["linked_account_id"] == savings_id
    assert body["linked_account_name"] == "Emergency"


async def test_contribution_without_transfer_updates_progress_only(
    client: AsyncClient, account_id: int
):
    savings = await client.post("/accounts", json={"name": "Save", "type": "savings"})
    savings_id = savings.json()["id"]
    goal = await client.post(
        "/goals",
        json={
            "name": "Trip",
            "target_amount": "1000.00",
            "linked_account_id": savings_id,
        },
    )
    goal_id = goal.json()["id"]

    before = {
        a["id"]: money(a["balance"]) for a in (await client.get("/accounts")).json()
    }

    resp = await client.post(
        f"/goals/{goal_id}/contributions",
        json={"amount": "100.00", "date": "2026-11-01", "create_transfer": False},
    )
    assert resp.status_code == 201
    assert money(resp.json()["current_amount"]) == Decimal("100.00")

    after = {
        a["id"]: money(a["balance"]) for a in (await client.get("/accounts")).json()
    }
    assert after[account_id] == before[account_id]
    assert after[savings_id] == before[savings_id]

    # No transfer row created.
    txs = (await client.get("/transactions", params={"type": "transfer"})).json()
    assert txs["total"] == 0


async def test_contribution_with_transfer_moves_balances_and_sets_transaction_id(
    client: AsyncClient, account_id: int
):
    savings = await client.post("/accounts", json={"name": "Save", "type": "savings"})
    savings_id = savings.json()["id"]

    # Fund the checking account so a transfer out is meaningful.
    await client.post(
        "/transactions",
        json={
            "account_id": account_id,
            "type": "income",
            "amount": "500.00",
            "description": "seed",
            "date": "2026-10-01",
            "category_id": None,
        },
    )

    goal = await client.post(
        "/goals",
        json={
            "name": "Laptop",
            "target_amount": "2000.00",
            "linked_account_id": savings_id,
        },
    )
    goal_id = goal.json()["id"]

    resp = await client.post(
        f"/goals/{goal_id}/contributions",
        json={
            "amount": "150.00",
            "date": "2026-11-02",
            "create_transfer": True,
            "from_account_id": account_id,
        },
    )
    assert resp.status_code == 201
    assert money(resp.json()["current_amount"]) == Decimal("150.00")

    accounts = {
        a["id"]: money(a["balance"]) for a in (await client.get("/accounts")).json()
    }
    assert accounts[account_id] == Decimal("350.00")  # 500 - 150
    assert accounts[savings_id] == Decimal("150.00")

    txs = (await client.get("/transactions", params={"type": "transfer"})).json()
    assert txs["total"] == 1
    transfer = txs["items"][0]
    assert transfer["account_id"] == account_id
    assert transfer["transfer_account_id"] == savings_id
    assert money(transfer["amount"]) == Decimal("150.00")


async def test_create_transfer_requires_linked_account(
    client: AsyncClient, account_id: int
):
    goal = await client.post(
        "/goals", json={"name": "Phantom", "target_amount": "100.00"}
    )
    goal_id = goal.json()["id"]

    resp = await client.post(
        f"/goals/{goal_id}/contributions",
        json={
            "amount": "50.00",
            "date": "2026-11-03",
            "create_transfer": True,
            "from_account_id": account_id,
        },
    )
    assert resp.status_code == 400


async def test_create_transfer_rejects_negative_amount(
    client: AsyncClient, account_id: int
):
    savings = await client.post("/accounts", json={"name": "Save", "type": "savings"})
    savings_id = savings.json()["id"]
    goal = await client.post(
        "/goals",
        json={
            "name": "Fund",
            "target_amount": "100.00",
            "linked_account_id": savings_id,
        },
    )
    goal_id = goal.json()["id"]

    # Positive first so a withdrawal is meaningful for progress.
    await client.post(
        f"/goals/{goal_id}/contributions",
        json={"amount": "80.00", "date": "2026-11-01"},
    )

    resp = await client.post(
        f"/goals/{goal_id}/contributions",
        json={
            "amount": "-20.00",
            "date": "2026-11-04",
            "create_transfer": True,
            "from_account_id": account_id,
        },
    )
    assert resp.status_code == 400

    # Tracker-only negative still works.
    ok = await client.post(
        f"/goals/{goal_id}/contributions",
        json={"amount": "-20.00", "date": "2026-11-04"},
    )
    assert ok.status_code == 201
    assert money(ok.json()["current_amount"]) == Decimal("60.00")


async def test_create_transfer_rejects_same_from_and_linked(client: AsyncClient):
    savings = await client.post("/accounts", json={"name": "Save", "type": "savings"})
    savings_id = savings.json()["id"]
    goal = await client.post(
        "/goals",
        json={
            "name": "Fund",
            "target_amount": "100.00",
            "linked_account_id": savings_id,
        },
    )
    goal_id = goal.json()["id"]

    resp = await client.post(
        f"/goals/{goal_id}/contributions",
        json={
            "amount": "10.00",
            "date": "2026-11-05",
            "create_transfer": True,
            "from_account_id": savings_id,
        },
    )
    assert resp.status_code == 400


async def test_update_goal_can_clear_linked_account(client: AsyncClient):
    savings = await client.post("/accounts", json={"name": "Save", "type": "savings"})
    savings_id = savings.json()["id"]
    goal = await client.post(
        "/goals",
        json={
            "name": "Fund",
            "target_amount": "100.00",
            "linked_account_id": savings_id,
        },
    )
    goal_id = goal.json()["id"]

    resp = await client.patch(f"/goals/{goal_id}", json={"linked_account_id": None})
    assert resp.status_code == 200
    assert resp.json()["linked_account_id"] is None
    assert resp.json()["linked_account_name"] is None
