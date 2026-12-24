"""Full-database backup export/import (services/backup_service.py) — only
the parts this change touched: subcategories (self-referential parent_id)
and tags (many-to-many) surviving a round trip, plus format-v2 fingerprint
and learning/import tables.
"""

from datetime import date, datetime, timezone
from decimal import Decimal

from httpx import AsyncClient
from sqlalchemy import select

from app.models.bank_import import MerchantCategoryRule
from app.models.enums import ImportSource
from app.models.receipt import ProductCategoryRule, ReceiptImport
from app.models.transaction import Transaction
from tests.helpers import txn_payload as _txn


async def test_backup_roundtrip_preserves_subcategories_and_tags(
    client: AsyncClient, account_id, categories
):
    parent = await client.post(
        "/categories",
        json={"name": "Custom Parent", "kind": "expense", "color": "#e34948"},
    )
    parent_id = parent.json()["id"]
    child = await client.post(
        "/categories",
        json={
            "name": "Custom Child",
            "kind": "expense",
            "color": "#e34948",
            "parent_id": parent_id,
        },
    )
    child_id = child.json()["id"]

    tag = (await client.post("/tags", json={"name": "Roundtrip"})).json()["id"]
    created = await client.post(
        "/transactions", json=_txn(account_id, category_id=child_id, tag_ids=[tag])
    )
    txn_id = created.json()["id"]

    export_resp = await client.get("/backup/export")
    assert export_resp.status_code == 200
    payload = export_resp.json()
    assert payload["aurum_backup_version"] == 2

    import_resp = await client.post("/backup/import", json=payload)
    assert import_resp.status_code == 200, import_resp.text

    refetched_categories = {
        c["id"]: c for c in (await client.get("/categories")).json()
    }
    assert refetched_categories[child_id]["parent_id"] == parent_id

    refetched_txn = next(
        t
        for t in (await client.get("/transactions")).json()["items"]
        if t["id"] == txn_id
    )
    assert [t["id"] for t in refetched_txn["tags"]] == [tag]


async def test_backup_roundtrip_preserves_fingerprint_and_learning_rules(
    client: AsyncClient, test_sessionmaker, account_id, categories
):
    """Format v2 must keep import_fingerprint and at least one learning /
    import-journal row through a full replace restore."""
    groceries_id = categories["Groceries"]["id"]
    fingerprint = "bank-fp-aabbccddee"

    async with test_sessionmaker() as session:
        txn = Transaction(
            account_id=account_id,
            category_id=groceries_id,
            type="expense",
            amount=Decimal("42.50"),
            description="Imported coffee",
            merchant="Cafe",
            date=date(2026, 3, 1),
            import_fingerprint=fingerprint,
            import_source=ImportSource.BANK,
        )
        session.add(txn)
        session.add(
            ReceiptImport(
                fn="fn1",
                fd="fd1",
                fp="fp1",
                merchant="Shop",
                receipt_date=date(2026, 3, 2),
                total=Decimal("10.00"),
                account_id=account_id,
                item_count=1,
            )
        )
        session.add(
            ProductCategoryRule(
                product_key="молоко",
                category_id=groceries_id,
                hit_count=3,
                last_used_at=datetime(2026, 3, 2, tzinfo=timezone.utc),
            )
        )
        session.add(
            MerchantCategoryRule(
                merchant_key="cafe",
                category_id=groceries_id,
                hit_count=2,
                last_used_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
            )
        )
        await session.commit()

    export_resp = await client.get("/backup/export")
    assert export_resp.status_code == 200
    payload = export_resp.json()
    assert payload["aurum_backup_version"] == 2

    exported_txn = next(
        t for t in payload["transactions"] if t.get("import_fingerprint") == fingerprint
    )
    assert exported_txn["import_source"] == "bank"
    assert len(payload["receipt_imports"]) == 1
    assert payload["receipt_imports"][0]["fn"] == "fn1"
    assert len(payload["product_category_rules"]) == 1
    assert payload["product_category_rules"][0]["product_key"] == "молоко"
    assert len(payload["merchant_category_rules"]) == 1
    assert payload["merchant_category_rules"][0]["merchant_key"] == "cafe"

    import_resp = await client.post("/backup/import", json=payload)
    assert import_resp.status_code == 200, import_resp.text

    async with test_sessionmaker() as session:
        restored_txn = (
            await session.execute(
                select(Transaction).where(Transaction.import_fingerprint == fingerprint)
            )
        ).scalar_one()
        assert restored_txn.import_source == ImportSource.BANK
        assert restored_txn.amount == Decimal("42.50")

        receipt = (await session.execute(select(ReceiptImport))).scalar_one()
        assert receipt.fn == "fn1"
        assert receipt.account_id == account_id

        product_rule = (await session.execute(select(ProductCategoryRule))).scalar_one()
        assert product_rule.product_key == "молоко"
        assert product_rule.category_id == groceries_id
        assert product_rule.hit_count == 3

        merchant_rule = (
            await session.execute(select(MerchantCategoryRule))
        ).scalar_one()
        assert merchant_rule.merchant_key == "cafe"
        assert merchant_rule.hit_count == 2


async def test_backup_import_rejects_version_1(client: AsyncClient):
    export_resp = await client.get("/backup/export")
    assert export_resp.status_code == 200
    payload = export_resp.json()
    payload["aurum_backup_version"] = 1

    resp = await client.post("/backup/import", json=payload)
    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert "Unsupported backup version 1" in detail
    assert "supports 2" in detail


async def test_backup_import_rejects_transaction_with_unknown_tag_id(
    client: AsyncClient, account_id, categories
):
    export_resp = await client.get("/backup/export")
    payload = export_resp.json()

    created = await client.post(
        "/transactions",
        json=_txn(
            account_id, category_id=categories["Groceries"]["id"], date="2026-01-01"
        ),
    )
    payload["transactions"] = (await client.get("/transactions")).json()["items"]
    # Reshape to the backup wire format (flat FKs, not nested account/category
    # objects) and inject a tag_id that doesn't exist in payload["tags"].
    payload["transactions"] = [
        {
            "id": t["id"],
            "account_id": t["account_id"],
            "category_id": t["category_id"],
            "transfer_account_id": t["transfer_account_id"],
            "type": t["type"],
            "amount": t["amount"],
            "description": t["description"],
            "merchant": t["merchant"],
            "notes": t["notes"],
            "date": t["date"],
            "tag_ids": [999999] if t["id"] == created.json()["id"] else [],
            "import_fingerprint": t.get("import_fingerprint"),
            "import_source": t.get("import_source", "manual"),
        }
        for t in payload["transactions"]
    ]

    resp = await client.post("/backup/import", json=payload)
    assert resp.status_code == 400
