"""Pydantic schemas for Russian receipt import."""

from datetime import date as date_
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator


class ReceiptFiscalFields(BaseModel):
    fn: str = Field(min_length=1, max_length=32)
    fd: str = Field(min_length=1, max_length=32)
    fp: str = Field(min_length=1, max_length=32)
    t: str = Field(
        min_length=1, max_length=32, description="Receipt datetime as on the QR (t=…)"
    )
    s: str = Field(
        min_length=1, max_length=32, description="Total sum as on the QR (s=…)"
    )
    n: str = Field(default="1", max_length=8)


class ReceiptFetchRequest(BaseModel):
    qrraw: str | None = Field(default=None, max_length=512)
    fiscal: ReceiptFiscalFields | None = None

    @model_validator(mode="after")
    def _require_source(self) -> "ReceiptFetchRequest":
        has_qr = bool(self.qrraw and self.qrraw.strip())
        if not has_qr and self.fiscal is None:
            raise ValueError("Provide qrraw or fiscal fields")
        return self


class ReceiptItemRead(BaseModel):
    id: int
    name: str
    amount: Decimal
    quantity: Decimal


class ReceiptSuggestionRead(BaseModel):
    item_id: int
    category_id: int | None
    source: str


class ReceiptFetchResponse(BaseModel):
    merchant: str | None
    date: date_
    total: Decimal
    fiscal: ReceiptFiscalFields
    items: list[ReceiptItemRead]
    suggestions: list[ReceiptSuggestionRead]
    already_imported: bool = False


class ReceiptCommitItem(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    quantity: Decimal = Field(default=Decimal("1"), gt=0)
    category_id: int


class ReceiptCommitRequest(BaseModel):
    account_id: int
    merchant: str | None = Field(default=None, max_length=150)
    date: date_
    total: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    fiscal: ReceiptFiscalFields
    items: list[ReceiptCommitItem] = Field(min_length=1, max_length=500)


class ReceiptCommitResponse(BaseModel):
    created: int
    receipt_import_id: int


class ReceiptStatusResponse(BaseModel):
    configured: bool
