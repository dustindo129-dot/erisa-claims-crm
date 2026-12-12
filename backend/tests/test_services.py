from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select

from app import models, services


def _claim(db, account_id, claim_number):
    return db.scalar(
        select(models.Claim).where(
            models.Claim.account_id == account_id,
            models.Claim.claim_number == claim_number,
        )
    )


def test_appeal_deadline_is_180_days_after_denial_received(db):
    claim = _claim(db, "H08", "6362939")  # denial_received 2026-10-27
    assert services.appeal_deadline(claim) == claim.denial_received_date + timedelta(days=180)


def test_deadline_unknown_when_denial_received_missing(db):
    claim = _claim(db, "H03", "9526367")  # missing denial_received_date
    assert services.appeal_deadline(claim) is None
    assert services.days_until_deadline(claim) is None


def test_fully_paid_claim_detected_from_payments(db):
    # H03 4985042: expected 11141.43, one payment of 11141.43.
    claim = _claim(db, "H03", "4985042")
    paid = services.payments_total(db, claim.id)
    fin = services.financials(claim, paid)
    assert fin["is_paid"] is True
    assert fin["outstanding_amount"] == 0


def test_partial_payment_is_not_paid(db):
    # H05 3601158: partial payment of 3200 against a larger expected amount.
    claim = _claim(db, "H05", "3601158")
    paid = services.payments_total(db, claim.id)
    fin = services.financials(claim, paid)
    assert fin["is_paid"] is False
    assert fin["is_partially_paid"] is True


def test_queue_excludes_paid_and_final_denied(db):
    items = services.build_queue(db, today=date(2026, 12, 12))
    ids = {it["claim"].id for it in items}
    paid = _claim(db, "H03", "4985042")
    assert paid.id not in ids
    final = _claim(db, "H07", "3958292")  # if final-denied it should be out
    for it in items:
        c = it["claim"]
        assert c.status not in models.CLOSED_STATUSES


def test_queue_is_ordered_by_deadline_then_outstanding(db):
    items = services.build_queue(db, today=date(2026, 12, 12))
    with_deadline = [it["days_until_deadline"] for it in items if it["days_until_deadline"] is not None]
    # Deadlines must be non-decreasing (most urgent / overdue first).
    assert with_deadline == sorted(with_deadline)
    # Items with a deadline come before those without.
    seen_none = False
    for it in items:
        if it["days_until_deadline"] is None:
            seen_none = True
        elif seen_none:
            raise AssertionError("claim with deadline appeared after one without")
