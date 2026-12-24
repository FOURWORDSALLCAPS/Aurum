"""Unit tests for Sber debit-card statement PDF parsing."""

from decimal import Decimal
from pathlib import Path

import pytest

from app.services.sber_pdf import SberPdfError, _parse_operations, parse_sber_debit_pdf


SAMPLE_LINES = [
    "Выписка по счёту дебетовой карты",
    "За период 05.10.2026 — 03.11.2026",
    "02.11.2026",
    "17:49",
    "Супермаркеты",
    "1 902,84",
    "25 871,34",
    "03.11.2026",
    "681153",
    "EXAMPLE MARKET 001 CITY RUS. Операция по карте",
    "****1234",
    "02.11.2026",
    "17:54",
    "Перевод СБП",
    "540,00",
    "27 774,18",
    "02.11.2026",
    "840580",
    "Example Bank (Shop). Операция по карте ****1234",
    "29.10.2026",
    "10:58",
    "Прочие операции",
    "+44 591,58",
    "50 699,37",
    "29.10.2026",
    "114660",
    "Заработная плата. Операция по карте ****1234",
    "29.10.2026",
    "09:22",
    "Прочие операции",
    "+11 000,00",
    "17 343,79",
    "29.10.2026",
    "484270",
    "SBERBANK ONL@IN VKLAD-KARTA. Операция по карте ****1234",
    "23.10.2026",
    "23:14",
    "Прочие операции",
    "150 000,00",
    "10 405,04",
    "23.10.2026",
    "290241",
    "SBERBANK ONL@IN KARTA-VKLAD. Операция по карте ****1234",
]


def test_parse_operations_split_layout():
    ops = _parse_operations(SAMPLE_LINES)
    assert len(ops) == 5

    market = ops[0]
    assert market.amount == Decimal("1902.84")
    assert market.is_credit is False
    assert market.auth_code == "681153"
    assert "EXAMPLE MARKET" in market.description
    assert market.bank_category == "Супермаркеты"

    income = ops[2]
    assert income.is_credit is True
    assert income.amount == Decimal("44591.58")
    assert "Заработная плата" in income.description

    vklad = ops[3]
    assert vklad.is_credit is True
    assert "VKLAD-KARTA" in vklad.description

    karta = ops[4]
    assert karta.is_credit is False
    assert "KARTA-VKLAD" in karta.description


COMPACT_LINES = [
    "Выписка по счёту дебетовой карты",
    "02.11.2026 17:49 Супермаркеты 1 902,84 25 871,34",
    "03.11.2026 681153 EXAMPLE MARKET 001 CITY RUS. Операция по карте",
    "****1234",
    "29.10.2026 10:58 Прочие операции +44 591,58 50 699,37",
    "29.10.2026 114660 Заработная плата. Операция по карте ****1234",
    "29.10.2026 09:22 Прочие операции +11 000,00 17 343,79",
    "29.10.2026 484270 SBERBANK ONL@IN VKLAD-KARTA. Операция по карте ****1234",
]


def test_parse_operations_compact_layout():
    ops = _parse_operations(COMPACT_LINES)
    assert len(ops) == 3
    assert ops[0].amount == Decimal("1902.84")
    assert ops[0].auth_code == "681153"
    assert ops[1].is_credit is True
    assert "Заработная плата" in ops[1].description
    assert ops[2].is_credit is True
    assert "VKLAD-KARTA" in ops[2].description


def test_parse_rejects_empty_pdf_bytes():
    with pytest.raises(SberPdfError):
        parse_sber_debit_pdf(b"not a pdf")


_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "sber_debit_sample.pdf"


@pytest.mark.skipif(
    not _FIXTURE.exists(), reason="Local sample PDF fixture not present"
)
def test_parse_real_sample_pdf():
    # Fixture is gitignored (contains personal data) — copy a statement locally to run this.
    statement = parse_sber_debit_pdf(_FIXTURE.read_bytes())
    assert statement.card_last4 is None or len(statement.card_last4) == 4
    assert statement.period_from is not None
    assert statement.period_to is not None
    assert len(statement.operations) >= 1
    credits = [op for op in statement.operations if op.is_credit]
    assert any("VKLAD" in op.description.upper() for op in credits)
