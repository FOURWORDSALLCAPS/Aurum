"""Recurring hygiene: post dates next_due by default; skip advances schedule
without creating a Transaction. use_today=true restores legacy dating.
"""

from datetime import date, timedelta
from decimal import Decimal

from httpx import AsyncClient

from tests.helpers import money


async def _create_recurring(
    client: AsyncClient,
    *,
    account_id: int,
    category_id: int,
    anchor_date: str,
    amount: str = "50.00",
    description: str = "Rent",
) -> dict:
    resp = await client.post(
        "/recurring",
        json={
            "account_id": account_id,
            "category_id": category_id,
            "transfer_account_id": None,
            "type": "expense",
            "amount": amount,
            "description": description,
            "frequency": "monthly",
            "anchor_date": anchor_date,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_post_recurring_defaults_to_next_due_date(
    client: AsyncClient, account_id: int, categories: dict[str, dict]
):
    # Anchor far from today so a wrong "today" date would be obvious.
    anchor = (date.today() - timedelta(days=10)).isoformat()
    created = await _create_recurring(
        client,
        account_id=account_id,
        category_id=categories["Groceries"]["id"],
        anchor_date=anchor,
        description="Internet",
    )
    assert created["next_due_date"] == anchor
    assert created["last_posted_date"] is None

    before_tx_total = (await client.get("/transactions")).json()["total"]

    post = await client.post(f"/recurring/{created['id']}/post")
    assert post.status_code == 201, post.text
    body = post.json()
    assert body["last_posted_date"] == anchor
    # Next due advances one month from the posted (due) date.
    assert body["next_due_date"] != anchor

    txs = (await client.get("/transactions")).json()
    assert txs["total"] == before_tx_total + 1
    posted = next(t for t in txs["items"] if t["description"] == "Internet")
    assert posted["date"] == anchor
    assert money(posted["amount"]) == Decimal("50.00")


async def test_post_recurring_use_today_dates_transaction_today(
    client: AsyncClient, account_id: int, categories: dict[str, dict]
):
    anchor = (date.today() - timedelta(days=12)).isoformat()
    today = date.today().isoformat()
    created = await _create_recurring(
        client,
        account_id=account_id,
        category_id=categories["Groceries"]["id"],
        anchor_date=anchor,
        description="Gym",
    )

    post = await client.post(
        f"/recurring/{created['id']}/post", params={"use_today": True}
    )
    assert post.status_code == 201, post.text
    body = post.json()
    assert body["last_posted_date"] == today

    txs = (await client.get("/transactions")).json()
    posted = next(t for t in txs["items"] if t["description"] == "Gym")
    assert posted["date"] == today


async def test_skip_recurring_advances_without_transaction(
    client: AsyncClient, account_id: int, categories: dict[str, dict]
):
    anchor = (date.today() - timedelta(days=5)).isoformat()
    created = await _create_recurring(
        client,
        account_id=account_id,
        category_id=categories["Groceries"]["id"],
        anchor_date=anchor,
        description="Subscription",
    )
    before_tx_total = (await client.get("/transactions")).json()["total"]

    skip = await client.post(f"/recurring/{created['id']}/skip")
    assert skip.status_code == 200, skip.text
    body = skip.json()
    assert body["last_posted_date"] == anchor
    assert body["next_due_date"] != anchor

    txs = (await client.get("/transactions")).json()
    assert txs["total"] == before_tx_total
    assert all(t["description"] != "Subscription" for t in txs["items"])


async def test_skip_inactive_recurring_rejected(
    client: AsyncClient, account_id: int, categories: dict[str, dict]
):
    created = await _create_recurring(
        client,
        account_id=account_id,
        category_id=categories["Groceries"]["id"],
        anchor_date=date.today().isoformat(),
        description="Paused",
    )
    paused = await client.patch(
        f"/recurring/{created['id']}", json={"is_active": False}
    )
    assert paused.status_code == 200

    skip = await client.post(f"/recurring/{created['id']}/skip")
    assert skip.status_code == 400
