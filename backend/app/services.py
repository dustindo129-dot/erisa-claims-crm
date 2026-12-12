"""Derived business logic.

These helpers compute the things the CSV does NOT tell us truthfully:
the appeal deadline, how much money has actually arrived, and the order an
analyst should work claims in. Money comes only from the payments table, never
from the `status` column or from call notes.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import models
from .config import get_settings

settings = get_settings()
ZERO = Decimal("0.00")


def appeal_deadline(claim: models.Claim) -> date | None:
    """An appeal must be filed within 180 days of receiving the denial."""
    if claim.denial_received_date is None:
        return None
    return claim.denial_received_date + timedelta(days=settings.appeal_window_days)


def days_until_deadline(claim: models.Claim, today: date | None = None) -> int | None:
    deadline = appeal_deadline(claim)
    if deadline is None:
        return None
    today = today or date.today()
    return (deadline - today).days


def payments_total(db: Session, claim_id: int) -> Decimal:
    total = db.scalar(
        select(func.coalesce(func.sum(models.Payment.amount), 0)).where(
            models.Payment.claim_id == claim_id
        )
    )
    return Decimal(str(total or 0))


def _payment_totals_by_claim(db: Session) -> dict[int, Decimal]:
    rows = db.execute(
        select(models.Payment.claim_id, func.sum(models.Payment.amount)).where(
            models.Payment.claim_id.is_not(None)
        ).group_by(models.Payment.claim_id)
    ).all()
    return {cid: Decimal(str(total or 0)) for cid, total in rows}


def financials(claim: models.Claim, paid: Decimal) -> dict:
    """Derive paid / outstanding / paid-state for one claim."""
    expected = Decimal(str(claim.expected_amount)) if claim.expected_amount is not None else None
    if expected is None:
        outstanding = None
        is_paid = False
    else:
        outstanding = expected - paid
        if outstanding < ZERO:
            outstanding = ZERO
        # Treat as paid once the money that arrived covers what we expected.
        is_paid = paid >= expected and expected > ZERO
    return {
        "expected_amount": expected,
        "paid_amount": paid,
        "outstanding_amount": outstanding,
        "is_paid": is_paid,
        "is_partially_paid": paid > ZERO and not is_paid,
    }


def is_closed(claim: models.Claim) -> bool:
    return claim.status in models.CLOSED_STATUSES


def claim_is_active(claim: models.Claim, is_paid: bool) -> bool:
    """A claim is in the work queue unless it's fully paid or finally denied."""
    return not is_paid and not is_closed(claim)


def build_queue(db: Session, today: date | None = None) -> list[dict]:
    """Return active claims in the order an analyst should work them.

    Priority: soonest appeal deadline first (overdue at the very top), then the
    most money still owed. Claims with no computable deadline sort after those
    that have one, because we can't prove they're urgent.
    """
    today = today or date.today()
    totals = _payment_totals_by_claim(db)
    claims = db.scalars(select(models.Claim)).all()

    enriched: list[dict] = []
    for claim in claims:
        paid = totals.get(claim.id, ZERO)
        fin = financials(claim, paid)
        if not claim_is_active(claim, fin["is_paid"]):
            continue
        days = days_until_deadline(claim, today)
        enriched.append(
            {
                "claim": claim,
                "financials": fin,
                "deadline": appeal_deadline(claim),
                "days_until_deadline": days,
                "outstanding": fin["outstanding_amount"] or ZERO,
            }
        )

    def sort_key(item: dict):
        days = item["days_until_deadline"]
        has_deadline = days is not None
        # (deadline known first, then by days asc, then by outstanding desc)
        return (
            0 if has_deadline else 1,
            days if has_deadline else 0,
            -(item["outstanding"]),
        )

    enriched.sort(key=sort_key)
    return enriched
