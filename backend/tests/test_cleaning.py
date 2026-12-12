from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.ingest import cleaning


def test_normalize_claim_number_collapses_variants():
    # Leading spaces + leading zeros, and case differences, are the same claim.
    assert cleaning.normalize_claim_number(" 001895285") == "1895285"
    assert cleaning.normalize_claim_number("1895285") == "1895285"
    assert cleaning.normalize_claim_number("437517A") == "437517A"
    assert cleaning.normalize_claim_number("437517a") == "437517A"


def test_normalize_reference_trims_and_uppercases():
    assert cleaning.normalize_reference(" pmt-243161") == "PMT-243161"
    assert cleaning.normalize_reference("PMT-243161") == "PMT-243161"


def test_normalize_payer_groups_dirty_names():
    assert cleaning.normalize_payer("Pioneer Mutual Health ")[0] == "pioneer mutual health"
    assert cleaning.normalize_payer("BLUEBONNET EMPLOYEE HEALTH")[0] == "bluebonnet employee health"
    # Shouting names get a readable display.
    assert cleaning.normalize_payer("SUMMIT BENEFITS GROUP")[1] == "Summit Benefits Group"
    assert cleaning.normalize_payer("")[1] == "Unknown payer"
    assert cleaning.normalize_payer("   ")[1] == "Unknown payer"


def test_parse_money_handles_symbols_and_commas():
    assert cleaning.parse_money("$27,118.42") == Decimal("27118.42")
    assert cleaning.parse_money("27118.42") == Decimal("27118.42")
    assert cleaning.parse_money("") is None
    assert cleaning.parse_money(None) is None


def test_parse_date_accepts_both_formats():
    assert cleaning.parse_date("07/21/2026")[0] == date(2026, 7, 21)
    assert cleaning.parse_date("2026-08-24")[0] == date(2026, 8, 24)


def test_parse_date_rejects_sentinels():
    value, issue = cleaning.parse_date("01/01/1900")
    assert value is None and "sentinel" in issue
    value, issue = cleaning.parse_date("1999-01-01")
    assert value is None and "sentinel" in issue


def test_parse_date_blank_is_none_without_issue():
    assert cleaning.parse_date("") == (None, None)


def test_parse_datetime():
    dt = cleaning.parse_datetime("2026-09-18T12:43")
    assert dt is not None and dt.year == 2026 and dt.hour == 12
