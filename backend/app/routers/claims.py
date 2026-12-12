"""Claims, work queue, activities, status changes and the per-claim AI summary."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models, schemas, services
from ..ai import summaries
from ..db import get_db
from ..deps import get_current_user

router = APIRouter(tags=["claims"])


def _version_counts(db: Session) -> dict[int, int]:
    rows = db.execute(
        select(models.ClaimVersion.claim_id, func.count())
        .group_by(models.ClaimVersion.claim_id)
    ).all()
    return {cid: n for cid, n in rows}


def _f(value) -> float | None:
    return float(value) if value is not None else None


def to_summary(claim: models.Claim, paid, version_count: int, today: date) -> schemas.ClaimSummary:
    fin = services.financials(claim, paid)
    return schemas.ClaimSummary(
        id=claim.id,
        account_id=claim.account_id,
        hospital_name=claim.account.hospital_name if claim.account else None,
        claim_number=claim.claim_number,
        patient_ref=claim.patient_ref,
        payer=claim.payer.display_name if claim.payer else None,
        status=claim.status,
        denial_reason=claim.denial_reason,
        denial_received_date=claim.denial_received_date,
        appeal_deadline=services.appeal_deadline(claim),
        days_until_deadline=services.days_until_deadline(claim, today),
        next_follow_up=claim.next_follow_up,
        expected_amount=_f(fin["expected_amount"]),
        paid_amount=float(fin["paid_amount"]),
        outstanding_amount=_f(fin["outstanding_amount"]),
        is_paid=fin["is_paid"],
        is_partially_paid=fin["is_partially_paid"],
        version_count=version_count,
    )


@router.get("/claims", response_model=list[schemas.ClaimSummary])
def list_claims(
    db: Session = Depends(get_db),
    _: models.User = Depends(get_current_user),
    status_filter: str | None = Query(None, alias="status"),
    account_id: str | None = None,
    q: str | None = None,
):
    stmt = select(models.Claim)
    if status_filter:
        stmt = stmt.where(models.Claim.status == status_filter)
    if account_id:
        stmt = stmt.where(models.Claim.account_id == account_id)
    if q:
        like = f"%{q.strip().upper()}%"
        stmt = stmt.where(
            (models.Claim.claim_number.like(like))
            | (func.upper(models.Claim.patient_ref).like(like))
        )
    claims = db.scalars(stmt).all()
    totals = services._payment_totals_by_claim(db)
    vcounts = _version_counts(db)
    today = date.today()
    return [
        to_summary(c, totals.get(c.id, services.ZERO), vcounts.get(c.id, 1), today)
        for c in claims
    ]


@router.get("/queue", response_model=list[schemas.ClaimSummary])
def work_queue(
    db: Session = Depends(get_db),
    _: models.User = Depends(get_current_user),
):
    today = date.today()
    vcounts = _version_counts(db)
    items = services.build_queue(db, today)
    return [
        to_summary(it["claim"], it["financials"]["paid_amount"], vcounts.get(it["claim"].id, 1), today)
        for it in items
    ]


def _get_claim(db: Session, claim_id: int) -> models.Claim:
    claim = db.get(models.Claim, claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found")
    return claim


@router.get("/claims/{claim_id}", response_model=schemas.ClaimDetail)
def claim_detail(
    claim_id: int,
    db: Session = Depends(get_db),
    _: models.User = Depends(get_current_user),
):
    claim = _get_claim(db, claim_id)
    paid = services.payments_total(db, claim.id)
    vcounts = _version_counts(db)
    base = to_summary(claim, paid, vcounts.get(claim.id, 1), date.today())

    user_by_id = {u.id: u.name for u in db.scalars(select(models.User)).all()}
    activities = db.scalars(
        select(models.Activity)
        .where(models.Activity.claim_id == claim.id)
        .order_by(models.Activity.activity_date.desc(), models.Activity.id.desc())
    ).all()
    payments = db.scalars(
        select(models.Payment)
        .where(models.Payment.claim_id == claim.id)
        .order_by(models.Payment.payment_date)
    ).all()
    changes = db.scalars(
        select(models.StatusChange)
        .where(models.StatusChange.claim_id == claim.id)
        .order_by(models.StatusChange.changed_at.desc())
    ).all()
    versions = db.scalars(
        select(models.ClaimVersion)
        .where(models.ClaimVersion.claim_id == claim.id)
        .order_by(models.ClaimVersion.source_created_at)
    ).all()

    return schemas.ClaimDetail(
        **base.model_dump(),
        date_of_service=claim.date_of_service,
        billed_amount=_f(claim.billed_amount),
        denial_date=claim.denial_date,
        activities=[
            schemas.ActivityOut(
                id=a.id,
                activity_date=a.activity_date,
                type=a.type,
                author=a.author,
                note=a.note,
                is_superseded=a.is_superseded,
                corrected_from_id=a.corrected_from_id,
                created_at=a.created_at,
            )
            for a in activities
        ],
        payments=[
            schemas.PaymentOut(
                id=p.id,
                reference=p.reference,
                payment_date=p.payment_date,
                amount=float(p.amount),
                linked=p.claim_id is not None,
            )
            for p in payments
        ],
        status_changes=[
            schemas.StatusChangeOut(
                id=c.id,
                from_status=c.from_status,
                to_status=c.to_status,
                reason=c.reason,
                changed_by=user_by_id.get(c.changed_by_user_id),
                changed_at=c.changed_at,
            )
            for c in changes
        ],
        versions=[
            schemas.ClaimVersionOut(
                id=v.id,
                status=v.status,
                expected_amount=_f(v.expected_amount),
                denial_received_date=v.denial_received_date,
                source_created_at=v.source_created_at,
                created_at=v.created_at,
            )
            for v in versions
        ],
    )


_ACTIVITY_TYPES = {"Call", "Email", "Chat", "Note"}


@router.post("/claims/{claim_id}/activities", response_model=schemas.ActivityOut, status_code=201)
def log_activity(
    claim_id: int,
    payload: schemas.ActivityCreate,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    claim = _get_claim(db, claim_id)
    if payload.type not in _ACTIVITY_TYPES:
        raise HTTPException(status_code=422, detail=f"type must be one of {sorted(_ACTIVITY_TYPES)}")
    if not payload.note.strip():
        raise HTTPException(status_code=422, detail="note cannot be empty")
    activity = models.Activity(
        claim_id=claim.id,
        activity_date=payload.activity_date or date.today(),
        type=payload.type,
        author=user.name,
        note=payload.note.strip(),
        created_by_user_id=user.id,
    )
    db.add(activity)
    db.commit()
    db.refresh(activity)
    return schemas.ActivityOut(
        id=activity.id,
        activity_date=activity.activity_date,
        type=activity.type,
        author=activity.author,
        note=activity.note,
        is_superseded=activity.is_superseded,
        corrected_from_id=activity.corrected_from_id,
        created_at=activity.created_at,
    )


@router.put("/claims/{claim_id}/activities/{activity_id}", response_model=schemas.ActivityOut)
def correct_activity(
    claim_id: int,
    activity_id: int,
    payload: schemas.ActivityCorrect,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """Correct a mistaken entry. The original is kept and marked superseded so
    the audit trail of what was first recorded is never lost."""
    original = db.get(models.Activity, activity_id)
    if original is None or original.claim_id != claim_id:
        raise HTTPException(status_code=404, detail="Activity not found")
    if original.is_superseded:
        raise HTTPException(status_code=409, detail="Activity already corrected")
    if not payload.note.strip():
        raise HTTPException(status_code=422, detail="note cannot be empty")

    original.is_superseded = True
    correction = models.Activity(
        claim_id=claim_id,
        activity_date=payload.activity_date or original.activity_date or date.today(),
        type=payload.type or original.type,
        author=user.name,
        note=payload.note.strip(),
        corrected_from_id=original.id,
        created_by_user_id=user.id,
    )
    db.add(correction)
    db.commit()
    db.refresh(correction)
    return schemas.ActivityOut(
        id=correction.id,
        activity_date=correction.activity_date,
        type=correction.type,
        author=correction.author,
        note=correction.note,
        is_superseded=correction.is_superseded,
        corrected_from_id=correction.corrected_from_id,
        created_at=correction.created_at,
    )


@router.post("/claims/{claim_id}/status", response_model=schemas.ClaimDetail)
def change_status(
    claim_id: int,
    payload: schemas.StatusChangeRequest,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    claim = _get_claim(db, claim_id)
    if payload.to_status not in models.CLAIM_STATUSES:
        raise HTTPException(status_code=422, detail=f"status must be one of {models.CLAIM_STATUSES}")

    reopening = claim.status in models.CLOSED_STATUSES and payload.to_status not in models.CLOSED_STATUSES
    finalizing = payload.to_status in models.CLOSED_STATUSES
    if (reopening or finalizing) and not (payload.reason and payload.reason.strip()):
        verb = "reopen" if reopening else "finally deny"
        raise HTTPException(status_code=422, detail=f"A reason is required to {verb} a claim")

    db.add(
        models.StatusChange(
            claim_id=claim.id,
            from_status=claim.status,
            to_status=payload.to_status,
            reason=payload.reason.strip() if payload.reason else None,
            changed_by_user_id=user.id,
        )
    )
    claim.status = payload.to_status
    db.commit()
    return claim_detail(claim_id, db, user)


@router.post("/claims/{claim_id}/ai-summary", response_model=schemas.AITextOut)
def ai_summary(
    claim_id: int,
    db: Session = Depends(get_db),
    _: models.User = Depends(get_current_user),
):
    claim = _get_claim(db, claim_id)
    result = summaries.summarize_claim(db, claim)
    return schemas.AITextOut(**result)
