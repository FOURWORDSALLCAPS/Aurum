"""Parse Sberbank Online personal debit-card PDF statements into structured rows.

Targets the «Выписка по счёту дебетовой карты» layout (2025–2026 templates).
pypdf usually emits each operation as 2–3 compacted lines:

  DD.MM.YYYY HH:MM CATEGORY AMOUNT BALANCE
  DD.MM.YYYY AUTH DESCRIPTION…
  ****NNNN
"""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

from pypdf import PdfReader


class SberPdfError(Exception):
    """Raised when the PDF is not a supported Sber debit-card statement."""

    def __init__(self, message: str, *, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


_DATE = re.compile(r"^(\d{2})\.(\d{2})\.(\d{4})$")
_TIME = re.compile(r"^(\d{2}):(\d{2})$")
_AMOUNT = re.compile(r"^(\+)?(\d[\d\s]*),(\d{2})$")
_AUTH = re.compile(r"^(\d{5,8})$")
_PERIOD = re.compile(
    r"За период\s+(\d{2}\.\d{2}\.\d{4})\s*[—\-–]\s*(\d{2}\.\d{2}\.\d{4})",
    re.IGNORECASE,
)
_CARD_MASK = re.compile(r"[•*]{2,}\s*(\d{4})")
_ACCOUNT_NO = re.compile(r"(\d{5}\s*\d{3}\s*\d\s*\d{4}\s*\d{7})")

# Compact pypdf line: date + time + category + amount + balance
_COMPACT_PRIMARY = re.compile(
    r"^(\d{2}\.\d{2}\.\d{4})\s+(\d{2}:\d{2})\s+(.+?)\s+(\+?\d[\d\s\u00a0]*,\d{2})\s+(\d[\d\s\u00a0]*,\d{2})$"
)
# Compact detail line: processing date + auth + description
_COMPACT_DETAIL = re.compile(r"^(\d{2}\.\d{2}\.\d{4})\s+(\d{5,8})\s+(.+)$")

_SKIP_LINE_PREFIXES = (
    "выписка по счёту",
    "выписка по счету",
    "страница ",
    "дата операции",
    "дата обработки",
    "категория",
    "описание операции",
    "сумма в валюте",
    "остаток средств",
    "продолжение на следующей",
    "действителен",
    "для проверки",
    "заказано в",
    "пao сбербанк",
    "пао сбербанк",
    "денежные средства",
    "в выписке отображаются",
    "срок обработки",
    "дата формирования",
    "согласно статье",
    "скачать электронный",
    "проверить подпись",
    "www.sberbank",
    "ул. вавилова",
    "расшифровка операций",
    "итого по операциям",
    "владелец счёта",
    "номер счёта",
    "валюта ",
)


@dataclass(frozen=True)
class SberParsedOp:
    operation_date: date
    operation_time: str | None
    processing_date: date | None
    auth_code: str | None
    bank_category: str
    description: str
    amount: Decimal  # always positive
    is_credit: bool  # True = money in (+), False = money out
    balance: Decimal | None


@dataclass(frozen=True)
class SberParsedStatement:
    period_from: date | None
    period_to: date | None
    card_last4: str | None
    account_number: str | None
    operations: list[SberParsedOp]
    file_hash: str


def file_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _parse_ru_date(raw: str) -> date | None:
    match = _DATE.match(raw.strip())
    if not match:
        return None
    day, month, year = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _parse_amount(raw: str) -> tuple[Decimal, bool] | None:
    cleaned = raw.strip().replace("\xa0", " ")
    match = _AMOUNT.match(cleaned)
    if not match:
        return None
    is_credit = match.group(1) == "+"
    whole = match.group(2).replace(" ", "").replace("\xa0", "")
    frac = match.group(3)
    try:
        value = Decimal(f"{whole}.{frac}")
    except InvalidOperation:
        return None
    if value <= 0:
        return None
    return value, is_credit


def _is_noise(line: str) -> bool:
    lower = line.lower().strip()
    if not lower:
        return True
    return any(lower.startswith(prefix) for prefix in _SKIP_LINE_PREFIXES)


def _extract_text(data: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001 — pypdf raises assorted parse errors
        raise SberPdfError("Could not read PDF file") from exc
    parts: list[str] = []
    for page in reader.pages:
        parts.append(page.extract_text() or "")
    text = "\n".join(parts)
    if not text.strip():
        raise SberPdfError("PDF has no extractable text (scans are not supported)")
    return text


def _normalize_lines(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.replace("\xa0", " ").splitlines():
        line = " ".join(raw.split()).strip()
        if line:
            lines.append(line)
    return lines


def parse_sber_debit_pdf(data: bytes) -> SberParsedStatement:
    """Parse a Sber debit-card statement PDF into structured operations."""
    digest = file_sha256(data)
    text = _extract_text(data)
    lower = text.lower()
    if "выписка по счёт" not in lower and "выписка по счет" not in lower:
        raise SberPdfError(
            "Unsupported statement: expected Sber debit-card statement title"
        )

    period_from: date | None = None
    period_to: date | None = None
    period_match = _PERIOD.search(text)
    if period_match:
        period_from = _parse_ru_date(period_match.group(1))
        period_to = _parse_ru_date(period_match.group(2))

    card_last4: str | None = None
    card_match = _CARD_MASK.search(text)
    if card_match:
        card_last4 = card_match.group(1)

    account_number: str | None = None
    account_match = _ACCOUNT_NO.search(text)
    if account_match:
        account_number = re.sub(r"\s+", "", account_match.group(1))

    lines = _normalize_lines(text)
    operations = _parse_operations(lines)
    if not operations:
        raise SberPdfError("No operations found in statement")

    return SberParsedStatement(
        period_from=period_from,
        period_to=period_to,
        card_last4=card_last4,
        account_number=account_number,
        operations=operations,
        file_hash=digest,
    )


def _parse_operations(lines: list[str]) -> list[SberParsedOp]:
    """Parse operations from either compact (pypdf) or split-line layouts."""
    compact = _parse_operations_compact(lines)
    if compact:
        return compact
    return _parse_operations_split(lines)


def _parse_operations_compact(lines: list[str]) -> list[SberParsedOp]:
    ops: list[SberParsedOp] = []
    i = 0
    n = len(lines)
    while i < n:
        primary = _COMPACT_PRIMARY.match(lines[i])
        if not primary:
            i += 1
            continue

        op_date = _parse_ru_date(primary.group(1))
        time_str = primary.group(2)
        bank_category = primary.group(3).strip()
        amount_parsed = _parse_amount(primary.group(4))
        balance_parsed = _parse_amount(primary.group(5))
        if op_date is None or amount_parsed is None:
            i += 1
            continue
        amount, is_credit = amount_parsed
        balance = (
            balance_parsed[0] if balance_parsed and not balance_parsed[1] else None
        )

        processing_date: date | None = None
        auth_code: str | None = None
        desc_parts: list[str] = []
        j = i + 1
        if j < n:
            detail = _COMPACT_DETAIL.match(lines[j])
            if detail:
                processing_date = _parse_ru_date(detail.group(1))
                auth_code = detail.group(2)
                desc_parts.append(detail.group(3).strip())
                j += 1
                # Optional continuation / card mask line
                while j < n:
                    nxt = lines[j]
                    if _COMPACT_PRIMARY.match(nxt) or _is_noise(nxt):
                        break
                    if _COMPACT_DETAIL.match(nxt):
                        break
                    desc_parts.append(nxt)
                    j += 1
                    if "****" in nxt or "••••" in nxt:
                        break

        description = " ".join(desc_parts).strip() or bank_category
        ops.append(
            SberParsedOp(
                operation_date=op_date,
                operation_time=time_str,
                processing_date=processing_date,
                auth_code=auth_code,
                bank_category=bank_category,
                description=description[:500],
                amount=amount,
                is_credit=is_credit,
                balance=balance,
            )
        )
        i = j if j > i + 1 else i + 1

    return ops


def _parse_operations_split(lines: list[str]) -> list[SberParsedOp]:
    """Fallback for extractors that emit one field per line (synthetic tests / other tools)."""
    ops: list[SberParsedOp] = []
    i = 0
    n = len(lines)

    while i < n:
        op_date = _parse_ru_date(lines[i])
        if op_date is None:
            i += 1
            continue
        if i + 4 >= n:
            break

        time_str: str | None = None
        j = i + 1
        if j < n and _TIME.match(lines[j]):
            time_str = lines[j]
            j += 1

        if j >= n:
            break

        bank_category = lines[j]
        j += 1
        if j >= n:
            break

        amount_parsed = _parse_amount(lines[j])
        if amount_parsed is None:
            i += 1
            continue
        amount, is_credit = amount_parsed
        j += 1

        balance: Decimal | None = None
        if j < n:
            bal = _parse_amount(lines[j])
            if bal is not None and not bal[1]:
                balance = bal[0]
                j += 1

        processing_date: date | None = None
        if j < n:
            pd = _parse_ru_date(lines[j])
            if pd is not None:
                processing_date = pd
                j += 1

        auth_code: str | None = None
        if j < n and _AUTH.match(lines[j]):
            auth_code = lines[j]
            j += 1

        desc_parts: list[str] = []
        while j < n:
            nxt = lines[j]
            if _parse_ru_date(nxt) is not None:
                if j + 1 < n and (
                    _TIME.match(lines[j + 1]) or _parse_amount(lines[j + 1]) is not None
                ):
                    break
                if j + 2 < n and _TIME.match(lines[j + 1]):
                    break
                break
            if _is_noise(nxt):
                j += 1
                continue
            desc_parts.append(nxt)
            j += 1
            if "****" in nxt or "••••" in nxt:
                break

        description = " ".join(desc_parts).strip()
        if not description:
            description = bank_category

        if auth_code is None and processing_date is None and not desc_parts:
            i += 1
            continue

        ops.append(
            SberParsedOp(
                operation_date=op_date,
                operation_time=time_str,
                processing_date=processing_date,
                auth_code=auth_code,
                bank_category=bank_category,
                description=description[:500],
                amount=amount,
                is_credit=is_credit,
                balance=balance,
            )
        )
        i = j

    return ops


def build_fingerprint(
    *,
    account_id: int,
    auth_code: str | None,
    operation_date: date,
    amount: Decimal,
    is_credit: bool,
    description: str,
) -> str:
    """Stable dedup key for a bank row on a given Aurum account."""
    desc_key = re.sub(r"\s+", " ", description.strip().lower())[:80]
    payload = "|".join(
        [
            "sber",
            str(account_id),
            auth_code or "",
            operation_date.isoformat(),
            f"{amount:.2f}",
            "in" if is_credit else "out",
            desc_key,
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
