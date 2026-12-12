"""Recovery dashboard aggregates and the AI narrative."""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models, schemas, services
from ..ai import summaries
from ..db import get_db
from ..deps import get_current_user

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
ZERO = Decimal("0.00")


def _compute(db: Session) -> dict:
    today = date.today()
    accounts = {a.account_id: a.hospital_name for a in db.scalars(select(models.Account)).all()}
    payers = {p.id: p.display_name for p in db.scalars(select(models.Payer)).all()}
    claims = db.scalars(select(models.Claim)).all()
    payments = db.scalars(select(models.Payment)).all()
    claim_by_id = {c.id: c for c in claims}

    totals = services._payment_totals_by_claim(db)

    recovered_total = sum((Decimal(str(p.amount)) for p in payments), ZERO)
    recovered_this_month = sum(
        (
            Decimal(str(p.amount))
            for p in payments
            if p.payment_date
            and p.payment_date.year == today.year
            and p.payment_date.month == today.month
        ),
        ZERO,
    )

    by_month: dict[str, Decimal] = defaultdict(lambda: ZERO)
    by_hospital = defaultdict(lambda: {"recovered": ZERO, "outstanding": ZERO, "count": 0})
    by_payer = defaultdict(lambda: {"recovered": ZERO, "outstanding": ZERO, "count": 0})

    for p in payments:
        amt = Decimal(str(p.amount))
        if p.payment_date:
            by_month[p.payment_date.strftime("%Y-%m")] += amt
        hospital = accounts.get(p.account_id, p.account_id)
        by_hospital[hospital]["recovered"] += amt
        claim = claim_by_id.get(p.claim_id) if p.claim_id else None
        payer_name = payers.get(claim.payer_id) if claim and claim.payer_id else "Unlinked / unknown payer"
        by_payer[payer_name]["recovered"] += amt

    open_claims = paid_claims = overdue_claims = 0
    outstanding_total = ZERO
    for c in claims:
        paid = totals.get(c.id, ZERO)
        fin = services.financials(c, paid)
        if fin["is_paid"]:
            paid_claims += 1
            continue
        if services.is_closed(c):
            continue
        open_claims += 1
        out = fin["outstanding_amount"] or ZERO
        outstanding_total += out
        hospital = accounts.get(c.account_id, c.account_id)
        by_hospital[hospital]["outstanding"] += out
        by_hospital[hospital]["count"] += 1
        payer_name = payers.get(c.payer_id, "Unknown payer")
        by_payer[payer_name]["outstanding"] += out
        by_payer[payer_name]["count"] += 1
        days = services.days_until_deadline(c, today)
        if days is not None and days < 0:
            overdue_claims += 1

    def months_sorted():
        return [
            schemas.DashboardBucket(label=k, recovered=float(by_month[k]))
            for k in sorted(by_month)
        ]

    def buckets(source: dict):
        items = [
            schemas.DashboardBucket(
                label=label,
                recovered=float(v["recovered"]),
                outstanding=float(v["outstanding"]),
                claim_count=v["count"],
            )
            for label, v in source.items()
        ]
        items.sort(key=lambda b: b.recovered, reverse=True)
        return items

    return {
        "recovered_this_month": float(recovered_this_month),
        "recovered_total": float(recovered_total),
        "outstanding_total": float(outstanding_total),
        "open_claims": open_claims,
        "paid_claims": paid_claims,
        "overdue_claims": overdue_claims,
        "by_month": [b.model_dump() for b in months_sorted()],
        "by_hospital": [b.model_dump() for b in buckets(by_hospital)],
        "by_payer": [b.model_dump() for b in buckets(by_payer)],
    }


@router.get("", response_model=schemas.DashboardOut)
def dashboard(db: Session = Depends(get_db), _: models.User = Depends(get_current_user)):
    return schemas.DashboardOut(**_compute(db))


@router.post("/narrative", response_model=schemas.AITextOut)
def dashboard_narrative(
    db: Session = Depends(get_db), _: models.User = Depends(get_current_user)
):
    data = _compute(db)
    return schemas.AITextOut(**summaries.dashboard_narrative(data))
