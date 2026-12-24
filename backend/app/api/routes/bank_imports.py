"""Sberbank personal PDF statement import — parse preview + commit."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.api.routes.transactions import _ensure_category_matches_type
from app.models.account import Account
from app.models.bank_import import BankImport, BankProductMapping, MerchantCategoryRule
from app.models.enums import ImportSource, TransactionType
from app.models.transaction import Transaction
from app.schemas.bank_import import (
    BankImportCommitRequest,
    BankImportCommitResponse,
    BankImportParseMeta,
    BankImportParseResponse,
    BankImportRowRead,
)
from app.services.bank_classify import classify_operations, upsert_merchant_rule
from app.services.recurring_service import skip_recurring
from app.services.sber_pdf import SberPdfError, parse_sber_debit_pdf

router = APIRouter(prefix="/bank-imports", tags=["bank-imports"])

_MAX_PDF_BYTES = 15 * 1024 * 1024


async def _get_account(session: AsyncSession, account_id: int) -> Account:
    account = await session.get(Account, account_id)
    if account is None or account.is_archived:
        raise HTTPException(status_code=400, detail="Account not found")
    return account


async def _upsert_product_mapping(
    session: AsyncSession,
    *,
    product_key: str,
    account_id: int,
) -> None:
    result = await session.execute(
        select(BankProductMapping).where(
            BankProductMapping.bank == "sber",
            BankProductMapping.product_key == product_key,
        )
    )
    existing = result.scalar_one_or_none()
    if existing is None:
        session.add(
            BankProductMapping(
                bank="sber", product_key=product_key, account_id=account_id
            )
        )
    else:
        existing.account_id = account_id


@router.post("/parse", response_model=BankImportParseResponse)
async def parse_bank_statement(
    session: AsyncSession = Depends(get_session),
    file: UploadFile = File(...),
    account_id: int = Form(...),
    counterpart_account_id: int | None = Form(default=None),
) -> BankImportParseResponse:
    await _get_account(session, account_id)
    if counterpart_account_id is not None:
        await _get_account(session, counterpart_account_id)
        if counterpart_account_id == account_id:
            raise HTTPException(
                status_code=400,
                detail="counterpart_account_id must differ from account_id",
            )

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(raw) > _MAX_PDF_BYTES:
        raise HTTPException(status_code=400, detail="PDF is too large (max 15 MB)")

    try:
        statement = parse_sber_debit_pdf(raw)
    except SberPdfError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    classified = await classify_operations(
        session,
        statement_account_id=account_id,
        counterpart_account_id=counterpart_account_id,
        operations=statement.operations,
    )
    # Persist any categories auto-created from Sber labels during classify.
    await session.commit()

    rows = [
        BankImportRowRead(
            index=row.index,
            operation_date=row.operation_date,
            processing_date=row.processing_date,
            auth_code=row.auth_code,
            bank_category=row.bank_category,
            description=row.description,
            amount=row.amount,
            is_credit=row.is_credit,
            balance=row.balance,
            fingerprint=row.fingerprint,
            suggested_type=row.suggested_type,
            suggested_account_id=row.suggested_account_id,
            suggested_transfer_account_id=row.suggested_transfer_account_id,
            suggested_category_id=row.suggested_category_id,
            category_source=row.category_source,
            confidence=row.confidence,
            skip_reason=row.skip_reason,
            matched_receipt_id=row.matched_receipt_id,
            needs_review=row.needs_review,
            default_skip=row.skip_reason is not None,
            matched_recurring_id=row.matched_recurring_id,
            suggest_skip_recurring=row.suggest_skip_recurring,
        )
        for row in classified
    ]

    return BankImportParseResponse(
        meta=BankImportParseMeta(
            period_from=statement.period_from,
            period_to=statement.period_to,
            card_last4=statement.card_last4,
            account_number=statement.account_number,
            file_hash=statement.file_hash,
            operation_count=len(rows),
        ),
        rows=rows,
    )


@router.post("/commit", response_model=BankImportCommitResponse, status_code=201)
async def commit_bank_statement(
    payload: BankImportCommitRequest,
    session: AsyncSession = Depends(get_session),
) -> BankImportCommitResponse:
    await _get_account(session, payload.account_id)
    if payload.counterpart_account_id is not None:
        await _get_account(session, payload.counterpart_account_id)

    created = 0
    skipped = 0
    seen_fingerprints: set[str] = set()
    pending_merchant_rules: dict[str, MerchantCategoryRule] = {}

    for item in payload.items:
        # Mark the matched recurring template as done for this period without a second txn.
        if item.mark_recurring_done:
            if item.matched_recurring_id is None:
                raise HTTPException(
                    status_code=400,
                    detail=f"Row {item.index}: matched_recurring_id is required when mark_recurring_done is true",
                )
            await skip_recurring(session, item.matched_recurring_id, commit=False)
            skipped += 1
            continue

        if item.skip:
            skipped += 1
            continue

        if item.fingerprint in seen_fingerprints:
            skipped += 1
            continue
        seen_fingerprints.add(item.fingerprint)

        existing = await session.execute(
            select(Transaction.id)
            .where(Transaction.import_fingerprint == item.fingerprint)
            .limit(1)
        )
        if existing.scalar_one_or_none() is not None:
            skipped += 1
            continue

        if item.type == TransactionType.TRANSFER:
            if not item.transfer_account_id:
                raise HTTPException(
                    status_code=400,
                    detail=f"Row {item.index}: transfer_account_id is required for transfers",
                )
            if item.transfer_account_id == item.account_id:
                raise HTTPException(
                    status_code=400,
                    detail=f"Row {item.index}: transfer accounts must differ",
                )
            await _get_account(session, item.account_id)
            await _get_account(session, item.transfer_account_id)
            if item.category_id is not None:
                raise HTTPException(
                    status_code=400,
                    detail=f"Row {item.index}: category_id is not valid for transfers",
                )
        else:
            if item.transfer_account_id is not None:
                raise HTTPException(
                    status_code=400,
                    detail=f"Row {item.index}: transfer_account_id only valid for transfers",
                )
            await _ensure_category_matches_type(session, item.category_id, item.type)
            # Expense/income without category is allowed for bank import (user can fix later),
            # but prefer requiring it for non-review paths — keep optional to match CSV.

        merchant = None
        if item.type != TransactionType.TRANSFER:
            merchant = (item.description or "")[:150] or None

        session.add(
            Transaction(
                account_id=item.account_id,
                category_id=(
                    item.category_id if item.type != TransactionType.TRANSFER else None
                ),
                transfer_account_id=item.transfer_account_id,
                type=item.type,
                amount=item.amount,
                description=item.description[:255],
                merchant=merchant,
                notes=f"Sber: {item.bank_category}" if item.bank_category else None,
                date=item.date,
                import_fingerprint=item.fingerprint,
                import_source=ImportSource.BANK,
            )
        )
        created += 1

        if item.type != TransactionType.TRANSFER and item.category_id is not None:
            await upsert_merchant_rule(
                session,
                item.description,
                item.category_id,
                pending=pending_merchant_rules,
            )

    # Remember which accounts were used so the next import can pre-select counterpart.
    if payload.counterpart_account_id is not None:
        await _upsert_product_mapping(
            session,
            product_key="savings:counterpart",
            account_id=payload.counterpart_account_id,
        )
    await _upsert_product_mapping(
        session,
        product_key=f"statement:{payload.account_id}",
        account_id=payload.account_id,
    )

    bank_import = BankImport(
        account_id=payload.account_id,
        file_hash=payload.file_hash,
        file_name=payload.file_name,
        bank="sber",
        period_from=payload.period_from,
        period_to=payload.period_to,
        created_count=created,
        skipped_count=skipped,
    )
    session.add(bank_import)
    await session.commit()
    await session.refresh(bank_import)

    return BankImportCommitResponse(
        created=created,
        skipped=skipped,
        bank_import_id=bank_import.id,
    )
