"""Client for proverkacheka.com fiscal receipt API."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

import httpx

from app.core.config import get_settings


class ProverkachekaError(Exception):
    """Raised when the provider rejects or fails a receipt lookup."""

    def __init__(self, message: str, *, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class NormalizedReceiptItem:
    index: int
    name: str
    amount: Decimal
    quantity: Decimal


@dataclass(frozen=True)
class NormalizedReceipt:
    fn: str
    fd: str
    fp: str
    merchant: str | None
    receipt_date: date
    total: Decimal
    items: list[NormalizedReceiptItem]
    raw: dict[str, Any]


def _kopecks_to_rubles(value: Any) -> Decimal:
    """ФНС often returns money as integer kopecks; sometimes already as float rubles."""
    if value is None:
        return Decimal("0.00")
    if isinstance(value, str):
        value = value.replace(",", ".").strip()
        if not value:
            return Decimal("0.00")
    number = Decimal(str(value))
    # Heuristic: values without a fractional part that look like kopecks (>= 100 for 1 RUB)
    # are converted; already-ruble floats (e.g. 349.93) keep their scale.
    if number == number.to_integral_value() and abs(number) >= 100:
        number = number / Decimal(100)
    return number.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _parse_receipt_date(raw: Any) -> date:
    if raw is None:
        raise ProverkachekaError("Receipt has no date", status_code=422)
    if isinstance(raw, (int, float)):
        # Unix seconds (occasionally returned by OFD payloads).
        return datetime.fromtimestamp(int(raw)).date()
    text = str(raw).strip()
    for fmt in (
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M",
        "%Y%m%dT%H%M%S",
        "%Y%m%dT%H%M",
        "%d.%m.%Y %H:%M:%S",
        "%d.%m.%Y %H:%M",
        "%Y-%m-%d",
    ):
        try:
            return datetime.strptime(
                text[:19] if "T" in text and len(text) > 19 else text, fmt
            ).date()
        except ValueError:
            continue
    # ISO with timezone / milliseconds
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError as exc:
        raise ProverkachekaError(
            f"Cannot parse receipt date: {text}", status_code=422
        ) from exc


def _pick(data: dict[str, Any], *keys: str, default: Any = None) -> Any:
    for key in keys:
        if key in data and data[key] is not None:
            return data[key]
    return default


def normalize_ticket_payload(payload: dict[str, Any]) -> NormalizedReceipt:
    """Turn a proverkacheka success body into a stable Aurum shape."""
    if payload.get("code") != 1:
        message = payload.get("data") or payload.get("message") or "Receipt not found"
        if isinstance(message, dict):
            message = message.get("message") or str(message)
        raise ProverkachekaError(str(message), status_code=422)

    data = payload.get("data") or {}
    ticket = data.get("json") if isinstance(data, dict) else None
    if not isinstance(ticket, dict):
        # Some responses nest under data directly.
        ticket = data if isinstance(data, dict) else {}
    if not ticket:
        raise ProverkachekaError("Empty receipt payload", status_code=502)

    fn = str(_pick(ticket, "fiscalDriveNumber", "fn", default="") or "")
    fd = str(_pick(ticket, "fiscalDocumentNumber", "fd", "i", default="") or "")
    fp = str(_pick(ticket, "fiscalSign", "fp", default="") or "")
    if not (fn and fd and fp):
        raise ProverkachekaError(
            "Receipt missing fiscal identifiers (fn/fd/fp)", status_code=422
        )

    merchant = _pick(ticket, "user", "retailPlace", "userInn")
    if merchant is not None:
        merchant = str(merchant).strip()[:255] or None

    receipt_date = _parse_receipt_date(_pick(ticket, "dateTime", "t"))
    total = _kopecks_to_rubles(_pick(ticket, "totalSum", "s", default=0))

    raw_items = ticket.get("items") or []
    items: list[NormalizedReceiptItem] = []
    for index, raw_item in enumerate(raw_items):
        if not isinstance(raw_item, dict):
            continue
        name = str(_pick(raw_item, "name", "productName", default="") or "").strip()
        if not name:
            name = f"Позиция {index + 1}"
        # Prefer line sum; fall back to price * quantity.
        line_sum = _pick(raw_item, "sum", "total", "amount")
        if line_sum is None:
            price = _kopecks_to_rubles(_pick(raw_item, "price", default=0))
            qty = Decimal(str(_pick(raw_item, "quantity", "qty", default=1) or 1))
            amount = (price * qty).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        else:
            amount = _kopecks_to_rubles(line_sum)
        quantity = Decimal(str(_pick(raw_item, "quantity", "qty", default=1) or 1))
        if amount <= 0:
            continue
        items.append(
            NormalizedReceiptItem(
                index=index,
                name=name[:255],
                amount=amount,
                quantity=quantity,
            )
        )

    if not items:
        raise ProverkachekaError(
            "Receipt has no purchasable line items", status_code=422
        )

    return NormalizedReceipt(
        fn=fn,
        fd=fd,
        fp=fp,
        merchant=merchant,
        receipt_date=receipt_date,
        total=total,
        items=items,
        raw=ticket,
    )


async def fetch_receipt(
    *,
    qrraw: str | None = None,
    fn: str | None = None,
    fd: str | None = None,
    fp: str | None = None,
    t: str | None = None,
    s: str | None = None,
    n: str | None = None,
) -> NormalizedReceipt:
    settings = get_settings()
    token = (settings.proverkacheka_token or "").strip()
    if not token:
        raise ProverkachekaError(
            "proverkacheka token is not configured", status_code=503
        )

    form: dict[str, str] = {"token": token}
    if qrraw and qrraw.strip():
        form["qrraw"] = qrraw.strip()
    else:
        if not all([fn, fd, fp, t, s]):
            raise ProverkachekaError(
                "Provide qrraw or full fiscal fields (fn, fd, fp, t, s)",
                status_code=422,
            )
        form.update(
            {
                "fn": str(fn).strip(),
                "fd": str(fd).strip(),
                "fp": str(fp).strip(),
                "t": str(t).strip(),
                "s": str(s).strip(),
                "n": str(n or "1").strip(),
            }
        )

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                settings.proverkacheka_url,
                data=form,
                headers={"Cookie": "ENGID=1.1"},
            )
    except httpx.HTTPError as exc:
        raise ProverkachekaError(
            f"proverkacheka request failed: {exc}", status_code=502
        ) from exc

    if response.status_code >= 500:
        raise ProverkachekaError("proverkacheka service unavailable", status_code=502)
    if response.status_code == 401:
        raise ProverkachekaError(
            "proverkacheka rejected the API token", status_code=502
        )
    if response.status_code >= 400:
        raise ProverkachekaError(
            f"proverkacheka returned HTTP {response.status_code}", status_code=502
        )

    try:
        payload = response.json()
    except ValueError as exc:
        raise ProverkachekaError(
            "proverkacheka returned non-JSON response", status_code=502
        ) from exc

    if not isinstance(payload, dict):
        raise ProverkachekaError(
            "Unexpected proverkacheka response shape", status_code=502
        )

    return normalize_ticket_payload(payload)
