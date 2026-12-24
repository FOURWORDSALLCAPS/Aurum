"""Classify Sber statement rows into Aurum income/expense/transfer/skip suggestions."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account
from app.models.bank_import import MerchantCategoryRule
from app.models.category import Category
from app.models.enums import CategoryKind, TransactionType
from app.models.receipt import ReceiptImport
from app.models.transaction import Transaction
from app.services.category_aliases import (
    index_categories_with_aliases,
    resolve_category_id,
)
from app.services.recurring_service import (
    list_active_recurring,
    match_recurring_for_bank_op,
)
from app.services.sber_pdf import SberParsedOp, build_fingerprint

_WHITESPACE = re.compile(r"\s+")

# High-confidence own-account transfer markers in Sber descriptions.
_VKLAD_TO_CARD = re.compile(r"VKLAD[-_]?KARTA", re.IGNORECASE)
_CARD_TO_VKLAD = re.compile(r"KARTA[-_]?VKLAD", re.IGNORECASE)

_INCOME_HINTS = (
    "заработная плата",
    "зарплата",
    "отпускные",
    "премия",
    "прочие выплаты",
    "поощрительн",
)

_BONUS_HINTS = (
    "отпускные",
    "премия",
    "поощрительн",
)

_NEEDS_REVIEW_HINTS = (
    "sbol",
    "перевод с карты",
    "перевод на карту",
    "mapp_sberbank",
    "перевод сбп",
)

# Bank category (RU, substring) → preferred Aurum expense names (first match wins).
# RU classifier names plus EN seed aliases so resolve hits seed Groceries etc.
# Keep lists specific: a broad parent like «Покупки» as fallback would block
# auto-creating useful Sber labels (e.g. «Одежда и аксессуары»).
_BANK_CATEGORY_MAP: list[tuple[str, tuple[str, ...]]] = [
    ("супермаркет", ("Продукты", "Groceries")),
    ("одежда", ("Одежда и аксессуары",)),
    ("аксессуар", ("Одежда и аксессуары",)),
    ("ресторан", ("Кафе и рестораны", "Dining Out")),
    ("фастфуд", ("Кафе и рестораны", "Dining Out")),
    ("кафе", ("Кафе и рестораны", "Dining Out")),
    ("здоровье", ("Здоровье", "Health & Fitness")),
    ("аптек", ("Лекарства", "Здоровье", "Health & Fitness")),
    ("красота", ("Красота",)),
    ("автомобил", ("Автомобиль", "Transportation")),
    ("топлив", ("Бензин",)),
    ("азс", ("Бензин",)),
    ("транспорт", ("Автомобиль", "Transportation")),
    ("отдых", ("Развлечения", "Entertainment")),
    ("развлечен", ("Развлечения", "Entertainment")),
    ("все для дома", ("Хозтовары",)),
    ("дом и ремонт", ("Ремонт",)),
    ("связь", ("Подписки", "Subscriptions")),
    ("подписк", ("Подписки", "Subscriptions")),
    ("цифровые товар", ("Развлечения", "Entertainment")),
    ("жкх", ("Коммуналка", "Housing & Utilities")),
    ("налог", ("Налоги и госуслуги",)),
    ("госуслуг", ("Налоги и госуслуги",)),
    ("перевод сбп", ("Переводы",)),
    ("перевод с карты", ("Переводы",)),
    ("перевод на карту", ("Переводы",)),
    ("оплата по qr", ("Прочее",)),
    ("прочие расходы", ("Прочее",)),
    ("прочие операции", ("Прочее",)),
]

# Sber labels that should never become their own Aurum category.
_GENERIC_BANK_CATEGORIES = frozenset(
    {
        "прочие операции",
        "прочие расходы",
        "прочее",
        "финансовые услуги",
        "сервис",
    }
)

_DEFAULT_NEW_CATEGORY_COLOR = "#eda100"


@dataclass
class ClassifiedBankRow:
    index: int
    operation_date: date
    processing_date: date | None
    auth_code: str | None
    bank_category: str
    description: str
    amount: Decimal
    is_credit: bool
    balance: Decimal | None
    fingerprint: str
    # Suggested Aurum fields
    suggested_type: TransactionType
    # For transfers: money leaves suggested_account_id → transfer_account_id
    suggested_account_id: int
    suggested_transfer_account_id: int | None
    suggested_category_id: int | None
    category_source: str  # rule | bank_map | none
    confidence: str  # high | low
    skip_reason: str | None  # receipt | duplicate | transfer_leg | None
    matched_receipt_id: int | None
    needs_review: bool
    matched_recurring_id: int | None = None
    suggest_skip_recurring: bool = False


def normalize_merchant_key(text: str) -> str:
    return _WHITESPACE.sub(" ", text.strip().lower())[:255]


def _merchant_from_description(description: str) -> str:
    # Drop trailing «Операция по карте ****NNNN».
    cleaned = re.sub(
        r"\.?\s*Операция по карте.*$", "", description, flags=re.IGNORECASE
    ).strip()
    cleaned = re.sub(r"\*{2,}\d{4}\s*$", "", cleaned).strip(" .")
    return cleaned[:150] if cleaned else description[:150]


async def _load_merchant_rules(session: AsyncSession) -> dict[str, int]:
    result = await session.execute(select(MerchantCategoryRule))
    return {row.merchant_key: row.category_id for row in result.scalars().all()}


async def _expense_categories_by_name(session: AsyncSession) -> dict[str, int]:
    result = await session.execute(
        select(Category).where(Category.kind == CategoryKind.EXPENSE)
    )
    return index_categories_with_aliases((c.name, c.id) for c in result.scalars().all())


async def _income_categories_by_name(session: AsyncSession) -> dict[str, int]:
    result = await session.execute(
        select(Category).where(Category.kind == CategoryKind.INCOME)
    )
    return index_categories_with_aliases((c.name, c.id) for c in result.scalars().all())


def _preferred_create_name(bank_category: str) -> str | None:
    """If the Sber label hits an alias map, prefer creating the first candidate name."""
    lower = bank_category.strip().lower()
    for needle, candidates in _BANK_CATEGORY_MAP:
        if needle in lower and candidates:
            return candidates[0]
    return None


async def _create_expense_under_shopping(
    session: AsyncSession,
    name: str,
    expense_names: dict[str, int],
) -> int:
    # Alias-aware: EN seed «Shopping» resolves via «покупки».
    parent_id = resolve_category_id(expense_names, "покупки", "Shopping")
    parent_color = _DEFAULT_NEW_CATEGORY_COLOR
    if parent_id is not None:
        parent = await session.get(Category, parent_id)
        if parent is not None:
            # «Покупки» is already a parent of other subcats — OK. If somehow nested, create top-level.
            if parent.parent_id is not None:
                parent_id = None
            else:
                parent_color = parent.color

    category = Category(
        name=name[:100],
        kind=CategoryKind.EXPENSE,
        icon=None,
        color=parent_color,
        sort_order=50,
        is_default=False,
        parent_id=parent_id,
    )
    session.add(category)
    await session.flush()
    expense_names[category.name.strip().lower()] = category.id
    return category.id


async def resolve_or_create_bank_category(
    session: AsyncSession,
    bank_category: str,
    expense_names: dict[str, int],
) -> tuple[int | None, str]:
    """Map Sber's category label to an Aurum expense category, creating one if needed.

    Returns (category_id, source) where source is bank_map | created | none.
    """
    label = _WHITESPACE.sub(" ", bank_category.strip())
    if not label:
        return None, "none"

    lower = label.lower()
    # Exact name / alias match (e.g. seed Groceries via «продукты», or renamed RU).
    exact = resolve_category_id(expense_names, lower)
    if exact is not None:
        return exact, "bank_map"

    # Alias map → existing Aurum category (RU candidate or EN seed).
    for needle, candidates in _BANK_CATEGORY_MAP:
        if needle not in lower:
            continue
        cid = resolve_category_id(expense_names, *candidates)
        if cid is not None:
            return cid, "bank_map"
        # Alias hit but preferred names missing → create the first candidate.
        preferred = candidates[0] if candidates else label
        if preferred.strip().lower() in _GENERIC_BANK_CATEGORIES:
            prochee = resolve_category_id(expense_names, "прочее")
            return (prochee, "bank_map") if prochee is not None else (None, "none")
        created_id = await _create_expense_under_shopping(
            session, preferred, expense_names
        )
        return created_id, "created"

    if lower in _GENERIC_BANK_CATEGORIES:
        prochee = resolve_category_id(expense_names, "прочее")
        return (prochee, "bank_map") if prochee is not None else (None, "none")

    # Unknown Sber label → create under «Покупки» / Shopping with the bank's wording.
    created_id = await _create_expense_under_shopping(session, label, expense_names)
    return created_id, "created"


def _looks_like_income(op: SberParsedOp) -> bool:
    blob = f"{op.bank_category} {op.description}".lower()
    return any(h in blob for h in _INCOME_HINTS)


def _needs_manual_review(op: SberParsedOp) -> bool:
    blob = f"{op.bank_category} {op.description}".lower()
    if _VKLAD_TO_CARD.search(op.description) or _CARD_TO_VKLAD.search(op.description):
        return False
    if _looks_like_income(op):
        return False
    return any(h in blob for h in _NEEDS_REVIEW_HINTS)


async def find_covering_receipt(
    session: AsyncSession,
    *,
    account_id: int,
    amount: Decimal,
    op_date: date,
    description: str,
) -> ReceiptImport | None:
    """S2: if a fiscal receipt already covers this bank expense, return it."""
    window_start = op_date - timedelta(days=1)
    window_end = op_date + timedelta(days=1)
    result = await session.execute(
        select(ReceiptImport).where(
            ReceiptImport.account_id == account_id,
            ReceiptImport.total == amount,
            ReceiptImport.receipt_date >= window_start,
            ReceiptImport.receipt_date <= window_end,
        )
    )
    candidates = list(result.scalars().all())
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]

    desc = description.lower()
    for receipt in candidates:
        if receipt.merchant and receipt.merchant.lower()[:8] in desc:
            return receipt
    return candidates[0]


async def find_existing_fingerprint(session: AsyncSession, fingerprint: str) -> bool:
    result = await session.execute(
        select(Transaction.id)
        .where(Transaction.import_fingerprint == fingerprint)
        .limit(1)
    )
    return result.scalar_one_or_none() is not None


async def find_existing_transfer_leg(
    session: AsyncSession,
    *,
    account_a: int,
    account_b: int,
    amount: Decimal,
    op_date: date,
) -> bool:
    """True if a transfer between these two accounts already exists for amount/date."""
    result = await session.execute(
        select(Transaction.id)
        .where(
            Transaction.type == TransactionType.TRANSFER,
            Transaction.amount == amount,
            Transaction.date == op_date,
            or_(
                and_(
                    Transaction.account_id == account_a,
                    Transaction.transfer_account_id == account_b,
                ),
                and_(
                    Transaction.account_id == account_b,
                    Transaction.transfer_account_id == account_a,
                ),
            ),
        )
        .limit(1)
    )
    return result.scalar_one_or_none() is not None


async def resolve_counterpart_account(
    session: AsyncSession,
    *,
    statement_account_id: int,
    counterpart_account_id: int | None,
) -> int | None:
    if (
        counterpart_account_id is not None
        and counterpart_account_id != statement_account_id
    ):
        account = await session.get(Account, counterpart_account_id)
        if account and not account.is_archived:
            return account.id
        return None

    result = await session.execute(
        select(Account).where(
            Account.is_archived.is_(False),
            Account.id != statement_account_id,
        )
    )
    accounts = list(result.scalars().all())
    savings = [a for a in accounts if a.type.value == "savings"]
    if len(savings) == 1:
        return savings[0].id
    return None


async def classify_operations(
    session: AsyncSession,
    *,
    statement_account_id: int,
    counterpart_account_id: int | None,
    operations: list[SberParsedOp],
) -> list[ClassifiedBankRow]:
    merchant_rules = await _load_merchant_rules(session)
    expense_names = await _expense_categories_by_name(session)
    income_names = await _income_categories_by_name(session)
    counterpart = await resolve_counterpart_account(
        session,
        statement_account_id=statement_account_id,
        counterpart_account_id=counterpart_account_id,
    )

    salary_id = resolve_category_id(income_names, "зарплата", "Salary")
    bonus_id = resolve_category_id(income_names, "премии и отпускные")
    other_income_id = resolve_category_id(
        income_names, "прочий доход", "Other Income", "прочее"
    )
    transfers_expense_id = resolve_category_id(expense_names, "переводы", "Transfers")
    tax_id = resolve_category_id(expense_names, "налоги и госуслуги")
    active_recurring = await list_active_recurring(session)
    matched_recurring_ids: set[int] = set()

    rows: list[ClassifiedBankRow] = []
    for index, op in enumerate(operations):
        fingerprint = build_fingerprint(
            account_id=statement_account_id,
            auth_code=op.auth_code,
            operation_date=op.operation_date,
            amount=op.amount,
            is_credit=op.is_credit,
            description=op.description,
        )

        skip_reason: str | None = None
        matched_receipt_id: int | None = None
        suggested_type = TransactionType.EXPENSE
        suggested_account_id = statement_account_id
        suggested_transfer_account_id: int | None = None
        suggested_category_id: int | None = None
        category_source = "none"
        confidence = "high"
        needs_review = False

        if await find_existing_fingerprint(session, fingerprint):
            skip_reason = "duplicate"
        elif _CARD_TO_VKLAD.search(op.description) and not op.is_credit:
            # Card → savings
            suggested_type = TransactionType.TRANSFER
            suggested_account_id = statement_account_id
            suggested_transfer_account_id = counterpart
            confidence = "high" if counterpart else "low"
            needs_review = counterpart is None
            if counterpart and await find_existing_transfer_leg(
                session,
                account_a=statement_account_id,
                account_b=counterpart,
                amount=op.amount,
                op_date=op.operation_date,
            ):
                skip_reason = "transfer_leg"
        elif _VKLAD_TO_CARD.search(op.description) and op.is_credit:
            # Savings → card (money arrives on the card statement)
            suggested_type = TransactionType.TRANSFER
            if counterpart:
                suggested_account_id = counterpart
                suggested_transfer_account_id = statement_account_id
                confidence = "high"
                if await find_existing_transfer_leg(
                    session,
                    account_a=counterpart,
                    account_b=statement_account_id,
                    amount=op.amount,
                    op_date=op.operation_date,
                ):
                    skip_reason = "transfer_leg"
            else:
                suggested_account_id = statement_account_id
                suggested_transfer_account_id = None
                confidence = "low"
                needs_review = True
        elif op.is_credit and _looks_like_income(op):
            suggested_type = TransactionType.INCOME
            blob = f"{op.bank_category} {op.description}".lower()
            if any(h in blob for h in _BONUS_HINTS) and bonus_id:
                suggested_category_id = bonus_id
            else:
                suggested_category_id = salary_id or other_income_id
            category_source = "bank_map" if suggested_category_id else "none"
            confidence = "high"
        elif op.is_credit:
            # Unknown credit — likely transfer-in or refund; ask user
            suggested_type = TransactionType.INCOME
            suggested_category_id = other_income_id
            category_source = "bank_map" if other_income_id else "none"
            confidence = "low"
            needs_review = True
        else:
            # Debit / expense path — S2 receipt coverage first
            receipt = await find_covering_receipt(
                session,
                account_id=statement_account_id,
                amount=op.amount,
                op_date=op.operation_date,
                description=op.description,
            )
            if receipt is not None:
                skip_reason = "receipt"
                matched_receipt_id = receipt.id
            else:
                suggested_type = TransactionType.EXPENSE
                merchant_key = normalize_merchant_key(
                    _merchant_from_description(op.description)
                )
                blob = f"{op.bank_category} {op.description}".lower()
                if merchant_key in merchant_rules:
                    suggested_category_id = merchant_rules[merchant_key]
                    category_source = "rule"
                elif tax_id and any(
                    x in blob
                    for x in ("налог", "gosuslugi", "госуслуг", "фнс", "gibdd")
                ):
                    suggested_category_id = tax_id
                    category_source = "bank_map"
                elif (
                    _needs_manual_review(op)
                    and ("сбп" in blob or "перевод" in blob)
                    and transfers_expense_id
                ):
                    suggested_category_id = transfers_expense_id
                    category_source = "bank_map"
                else:
                    cid, source = await resolve_or_create_bank_category(
                        session, op.bank_category, expense_names
                    )
                    suggested_category_id = cid
                    category_source = source
                if _needs_manual_review(op):
                    confidence = "low"
                    needs_review = True

        matched_recurring_id: int | None = None
        suggest_skip_recurring = False
        # Only suggest when the row would otherwise become a new txn — avoid
        # overlapping with receipt/duplicate/transfer_leg skips.
        if skip_reason is None:
            match = match_recurring_for_bank_op(
                active_recurring,
                account_id=suggested_account_id,
                amount=op.amount,
                txn_type=suggested_type,
                op_date=op.operation_date,
                description=op.description,
                already_matched=matched_recurring_ids,
            )
            if match is not None:
                matched_recurring_id = match.id
                suggest_skip_recurring = True
                matched_recurring_ids.add(match.id)

        rows.append(
            ClassifiedBankRow(
                index=index,
                operation_date=op.operation_date,
                processing_date=op.processing_date,
                auth_code=op.auth_code,
                bank_category=op.bank_category,
                description=op.description,
                amount=op.amount,
                is_credit=op.is_credit,
                balance=op.balance,
                fingerprint=fingerprint,
                suggested_type=suggested_type,
                suggested_account_id=suggested_account_id,
                suggested_transfer_account_id=suggested_transfer_account_id,
                suggested_category_id=suggested_category_id,
                category_source=category_source,
                confidence=confidence,
                skip_reason=skip_reason,
                matched_receipt_id=matched_receipt_id,
                needs_review=needs_review and skip_reason is None,
                matched_recurring_id=matched_recurring_id,
                suggest_skip_recurring=suggest_skip_recurring,
            )
        )

    return rows


async def upsert_merchant_rule(
    session: AsyncSession,
    description: str,
    category_id: int,
    *,
    pending: dict[str, MerchantCategoryRule] | None = None,
) -> None:
    """Learn description→category. `pending` dedupes keys within one commit batch
    so repeated merchants (e.g. AUCHAN × N) don't UniqueViolation on flush."""
    from datetime import datetime, timezone

    key = normalize_merchant_key(_merchant_from_description(description))
    if not key:
        return
    now = datetime.now(timezone.utc)

    if pending is not None and key in pending:
        rule = pending[key]
        rule.category_id = category_id
        rule.hit_count = int(rule.hit_count) + 1
        rule.last_used_at = now
        return

    for obj in session.new:
        if isinstance(obj, MerchantCategoryRule) and obj.merchant_key == key:
            obj.category_id = category_id
            obj.hit_count = int(obj.hit_count) + 1
            obj.last_used_at = now
            if pending is not None:
                pending[key] = obj
            return

    result = await session.execute(
        select(MerchantCategoryRule).where(MerchantCategoryRule.merchant_key == key)
    )
    existing = result.scalar_one_or_none()
    if existing is None:
        rule = MerchantCategoryRule(
            merchant_key=key,
            category_id=category_id,
            hit_count=1,
        )
        session.add(rule)
        if pending is not None:
            pending[key] = rule
    else:
        existing.category_id = category_id
        existing.hit_count = int(existing.hit_count) + 1
        existing.last_used_at = now
        if pending is not None:
            pending[key] = existing
