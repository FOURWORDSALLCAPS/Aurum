"""Schemas for Sber PDF bank statement import (parse preview + commit)."""

from datetime import date as date_
from decimal import Decimal

from pydantic import BaseModel, Field

from app.models.enums import TransactionType


class BankImportParseMeta(BaseModel):
    period_from: date_ | None = None
    period_to: date_ | None = None
    card_last4: str | None = None
    account_number: str | None = None
    file_hash: str
    operation_count: int


class BankImportRowRead(BaseModel):
    index: int
    operation_date: date_
    processing_date: date_ | None = None
    auth_code: str | None = None
    bank_category: str
    description: str
    amount: Decimal
    is_credit: bool
    balance: Decimal | None = None
    fingerprint: str
    suggested_type: TransactionType
    suggested_account_id: int
    suggested_transfer_account_id: int | None = None
    suggested_category_id: int | None = None
    category_source: str
    confidence: str
    skip_reason: str | None = None
    matched_receipt_id: int | None = None
    needs_review: bool
    # Client may pre-check skip in UI; server re-validates on commit.
    default_skip: bool = False
    # Active recurring template that looks like this operation (account/amount/type + due ±3d).
    matched_recurring_id: int | None = None
    # Hint for UI: mark the template done via skip instead of creating a second txn.
    suggest_skip_recurring: bool = False


class BankImportParseResponse(BaseModel):
    meta: BankImportParseMeta
    rows: list[BankImportRowRead]


class BankImportCommitItem(BaseModel):
    index: int
    skip: bool = False
    type: TransactionType
    account_id: int
    transfer_account_id: int | None = None
    category_id: int | None = None
    description: str = Field(min_length=1, max_length=255)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    date: date_
    fingerprint: str = Field(min_length=16, max_length=64)
    auth_code: str | None = None
    bank_category: str | None = None
    is_credit: bool = False
    # When true with matched_recurring_id: advance the template schedule, do not create a txn.
    mark_recurring_done: bool = False
    matched_recurring_id: int | None = None


class BankImportCommitRequest(BaseModel):
    account_id: int
    counterpart_account_id: int | None = None
    file_hash: str = Field(min_length=32, max_length=64)
    file_name: str | None = Field(default=None, max_length=255)
    period_from: date_ | None = None
    period_to: date_ | None = None
    items: list[BankImportCommitItem] = Field(min_length=1, max_length=5000)


class BankImportCommitResponse(BaseModel):
    created: int
    skipped: int
    bank_import_id: int
