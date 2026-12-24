"""Russian fiscal receipt import via proverkacheka.com."""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.api.routes.transactions import _ensure_category_matches_type
from app.core.config import get_settings
from app.models.account import Account
from app.models.enums import ImportSource, TransactionType
from app.models.receipt import ReceiptImport
from app.models.transaction import Transaction
from app.services.sber_pdf import build_fingerprint
from app.schemas.receipt import (
    ReceiptCommitRequest,
    ReceiptCommitResponse,
    ReceiptFetchRequest,
    ReceiptFetchResponse,
    ReceiptFiscalFields,
    ReceiptItemRead,
    ReceiptStatusResponse,
    ReceiptSuggestionRead,
)
from app.services.proverkacheka import ProverkachekaError, fetch_receipt
from app.services.receipt_categorize import suggest_categories, upsert_product_rule

router = APIRouter(prefix="/receipts", tags=["receipts"])


def _require_token() -> None:
    if not (get_settings().proverkacheka_token or "").strip():
        raise HTTPException(
            status_code=503,
            detail="Receipt import is not configured. Set AURUM_PROVERKACHEKA_TOKEN.",
        )


@router.get("/status", response_model=ReceiptStatusResponse)
async def receipt_status() -> ReceiptStatusResponse:
    """Whether the proverkacheka token is present — never returns the secret."""
    configured = bool((get_settings().proverkacheka_token or "").strip())
    return ReceiptStatusResponse(configured=configured)


@router.post("/fetch", response_model=ReceiptFetchResponse)
async def fetch_fiscal_receipt(
    payload: ReceiptFetchRequest,
    session: AsyncSession = Depends(get_session),
) -> ReceiptFetchResponse:
    _require_token()
    try:
        if payload.qrraw and payload.qrraw.strip():
            receipt = await fetch_receipt(qrraw=payload.qrraw)
            # Prefer original QR datetime/sum strings when available for round-trip.
            fiscal = _fiscal_from_qrraw(
                payload.qrraw, receipt.fn, receipt.fd, receipt.fp, receipt
            )
        else:
            assert payload.fiscal is not None
            f = payload.fiscal
            receipt = await fetch_receipt(
                fn=f.fn, fd=f.fd, fp=f.fp, t=f.t, s=f.s, n=f.n
            )
            fiscal = ReceiptFiscalFields(
                fn=receipt.fn,
                fd=receipt.fd,
                fp=receipt.fp,
                t=f.t,
                s=f.s,
                n=f.n,
            )
    except ProverkachekaError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    already = await session.execute(
        select(ReceiptImport.id).where(
            ReceiptImport.fn == receipt.fn,
            ReceiptImport.fd == receipt.fd,
            ReceiptImport.fp == receipt.fp,
        )
    )
    already_imported = already.scalar_one_or_none() is not None

    items = [
        ReceiptItemRead(
            id=item.index, name=item.name, amount=item.amount, quantity=item.quantity
        )
        for item in receipt.items
    ]
    suggestions_raw = await suggest_categories(
        session, [(item.index, item.name) for item in receipt.items]
    )
    suggestions = [
        ReceiptSuggestionRead(
            item_id=s.item_index,
            category_id=s.category_id,
            source=s.source,
        )
        for s in suggestions_raw
    ]

    return ReceiptFetchResponse(
        merchant=receipt.merchant,
        date=receipt.receipt_date,
        total=receipt.total,
        fiscal=fiscal,
        items=items,
        suggestions=suggestions,
        already_imported=already_imported,
    )


@router.post("/commit", response_model=ReceiptCommitResponse, status_code=201)
async def commit_fiscal_receipt(
    payload: ReceiptCommitRequest,
    session: AsyncSession = Depends(get_session),
) -> ReceiptCommitResponse:
    _require_token()

    account = await session.get(Account, payload.account_id)
    if account is None:
        raise HTTPException(status_code=400, detail="Account not found")

    existing = await session.execute(
        select(ReceiptImport).where(
            ReceiptImport.fn == payload.fiscal.fn,
            ReceiptImport.fd == payload.fiscal.fd,
            ReceiptImport.fp == payload.fiscal.fp,
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail="This receipt was already imported")

    for item in payload.items:
        await _ensure_category_matches_type(
            session, item.category_id, TransactionType.EXPENSE
        )

    merchant = payload.merchant or None
    if merchant:
        merchant = merchant[:150]

    # Fingerprint the whole receipt so bank-import S2 can still match on ReceiptImport,
    # while individual lines get stable fingerprints for transaction-level dedup.
    fiscal_key = f"{payload.fiscal.fn}:{payload.fiscal.fd}:{payload.fiscal.fp}"
    transactions: list[Transaction] = []
    for line_index, item in enumerate(payload.items):
        await upsert_product_rule(session, item.name, item.category_id)
        line_fp = build_fingerprint(
            account_id=payload.account_id,
            auth_code=f"receipt:{fiscal_key}:{line_index}",
            operation_date=payload.date,
            amount=item.amount,
            is_credit=False,
            description=item.name,
        )
        transactions.append(
            Transaction(
                account_id=payload.account_id,
                category_id=item.category_id,
                type=TransactionType.EXPENSE,
                amount=item.amount,
                description=item.name[:255],
                merchant=merchant,
                notes=None,
                date=payload.date,
                import_fingerprint=line_fp,
                import_source=ImportSource.RECEIPT,
            )
        )

    receipt_import = ReceiptImport(
        fn=payload.fiscal.fn,
        fd=payload.fiscal.fd,
        fp=payload.fiscal.fp,
        merchant=merchant,
        receipt_date=payload.date,
        total=(
            payload.total
            if payload.total > 0
            else sum((i.amount for i in payload.items), Decimal("0"))
        ),
        account_id=payload.account_id,
        item_count=len(transactions),
    )

    session.add_all(transactions)
    session.add(receipt_import)
    await session.commit()
    await session.refresh(receipt_import)

    return ReceiptCommitResponse(
        created=len(transactions), receipt_import_id=receipt_import.id
    )


def _fiscal_from_qrraw(
    qrraw: str,
    fn: str,
    fd: str,
    fp: str,
    receipt,
) -> ReceiptFiscalFields:
    """Parse QR query params; fall back to values from the normalized ticket."""
    params: dict[str, str] = {}
    for part in qrraw.strip().lstrip("?").split("&"):
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        params[key] = value

    return ReceiptFiscalFields(
        fn=params.get("fn") or fn,
        fd=params.get("i") or params.get("fd") or fd,
        fp=params.get("fp") or fp,
        t=params.get("t") or receipt.receipt_date.strftime("%Y%m%dT%H%M"),
        s=params.get("s") or str(receipt.total),
        n=params.get("n") or "1",
    )
