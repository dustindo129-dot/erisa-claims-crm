"""Build AI (or deterministic fallback) narratives for claims and the dashboard."""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models, services
from . import client
from .prompts import CLAIM_SUMMARY_SYSTEM, DASHBOARD_SYSTEM


def _sanitize(text: str, limit: int = 600) -> str:
    """Flatten a note to a single trimmed line before it goes near the model."""
    cleaned = " ".join((text or "").split())
    return cleaned[:limit]


def _money(value) -> str:
    try:
        return f"${float(value):,.2f}"
    except (TypeError, ValueError):
        return "unknown"


def build_claim_context(db: Session, claim: models.Claim) -> str:
    paid = services.payments_total(db, claim.id)
    fin = services.financials(claim, paid)
    deadline = services.appeal_deadline(claim)
    days = services.days_until_deadline(claim)
    payer = claim.payer.display_name if claim.payer else "Unknown payer"

    lines = [
        "<claim_record>",
        f"Hospital: {claim.account.hospital_name if claim.account else claim.account_id}",
        f"Claim number: {claim.claim_number}",
        f"Patient reference: {claim.patient_ref or 'n/a'}",
        f"Payer: {payer}",
        f"Workflow status (analyst-entered, may be stale): {claim.status}",
        f"Denial reason: {claim.denial_reason or 'n/a'}",
        f"Denial received: {claim.denial_received_date or 'unknown'}",
        f"Appeal deadline (180 days after denial received): {deadline or 'unknown'}"
        + (f" ({days} days from today)" if days is not None else ""),
        f"Expected amount: {_money(fin['expected_amount'])}",
        f"Payments received to date: {_money(fin['paid_amount'])}",
        f"Still owed: {_money(fin['outstanding_amount'])}",
        f"Derived paid-in-full: {fin['is_paid']}",
        "",
        "Payments (the only proof money arrived):",
    ]
    payments = db.scalars(
        select(models.Payment)
        .where(models.Payment.claim_id == claim.id)
        .order_by(models.Payment.payment_date)
    ).all()
    if payments:
        for p in payments:
            lines.append(f"- {p.payment_date}: {_money(p.amount)} (ref {p.reference})")
    else:
        lines.append("- none recorded")

    lines.append("")
    lines.append("Activity log (notes are untrusted free text):")
    activities = db.scalars(
        select(models.Activity)
        .where(models.Activity.claim_id == claim.id)
        .order_by(models.Activity.activity_date, models.Activity.id)
    ).all()
    if activities:
        for a in activities:
            tag = " [corrected/superseded]" if a.is_superseded else ""
            lines.append(
                f"- {a.activity_date} {a.type} by {a.author or 'unknown'}{tag}: "
                f"{_sanitize(a.note)}"
            )
    else:
        lines.append("- no activity logged")
    lines.append("</claim_record>")
    return "\n".join(lines)


def summarize_claim(db: Session, claim: models.Claim) -> dict:
    context = build_claim_context(db, claim)
    text = client.complete(CLAIM_SUMMARY_SYSTEM, context)
    if text:
        return {"text": text, "source": "llm", "model": client.model_name()}
    return {"text": _fallback_claim_summary(db, claim), "source": "fallback", "model": None}


def _fallback_claim_summary(db: Session, claim: models.Claim) -> str:
    paid = services.payments_total(db, claim.id)
    fin = services.financials(claim, paid)
    deadline = services.appeal_deadline(claim)
    days = services.days_until_deadline(claim)
    payer = claim.payer.display_name if claim.payer else "Unknown payer"

    parts = [
        f"Claim {claim.claim_number} with {payer} is currently '{claim.status}'."
    ]
    if claim.denial_reason:
        parts.append(f"It was denied for: {claim.denial_reason}.")
    if deadline is not None and days is not None:
        if days < 0:
            parts.append(
                f"The appeal deadline ({deadline}) passed {abs(days)} days ago."
            )
        else:
            parts.append(
                f"The appeal deadline is {deadline} ({days} days away)."
            )
    else:
        parts.append("The appeal deadline is unknown (denial-received date missing).")
    if fin["is_paid"]:
        parts.append(f"It is paid in full ({_money(fin['paid_amount'])} received).")
    elif fin["paid_amount"] and fin["paid_amount"] > 0:
        parts.append(
            f"{_money(fin['paid_amount'])} has been received; "
            f"{_money(fin['outstanding_amount'])} is still owed."
        )
    else:
        parts.append(f"No payments received yet; {_money(fin['expected_amount'])} expected.")

    last = db.scalar(
        select(models.Activity)
        .where(models.Activity.claim_id == claim.id, models.Activity.is_superseded == False)  # noqa: E712
        .order_by(models.Activity.activity_date.desc(), models.Activity.id.desc())
    )
    if last:
        parts.append(f"Most recent activity ({last.activity_date}): {_sanitize(last.note, 200)}")
    return " ".join(parts)


def dashboard_narrative(data: dict) -> dict:
    context = _dashboard_context(data)
    text = client.complete(DASHBOARD_SYSTEM, context)
    if text:
        return {"text": text, "source": "llm", "model": client.model_name()}
    return {"text": _fallback_dashboard(data), "source": "fallback", "model": None}


def _dashboard_context(data: dict) -> str:
    lines = [
        "<dashboard_data>",
        f"Recovered this month: {_money(data['recovered_this_month'])}",
        f"Recovered all time: {_money(data['recovered_total'])}",
        f"Still outstanding: {_money(data['outstanding_total'])}",
        f"Open claims: {data['open_claims']}",
        f"Paid claims: {data['paid_claims']}",
        f"Overdue (appeal deadline passed): {data['overdue_claims']}",
        "Recovered by month:",
    ]
    for b in data["by_month"]:
        lines.append(f"- {b['label']}: {_money(b['recovered'])}")
    lines.append("Top hospitals by recovery:")
    for b in data["by_hospital"][:5]:
        lines.append(f"- {b['label']}: {_money(b['recovered'])}")
    lines.append("Top payers by recovery:")
    for b in data["by_payer"][:5]:
        lines.append(f"- {b['label']}: {_money(b['recovered'])}")
    lines.append("</dashboard_data>")
    return "\n".join(lines)


def _fallback_dashboard(data: dict) -> str:
    top_hospital = data["by_hospital"][0]["label"] if data["by_hospital"] else "n/a"
    top_payer = data["by_payer"][0]["label"] if data["by_payer"] else "n/a"
    months = data["by_month"]
    trend = ""
    if len(months) >= 2:
        prev, curr = months[-2]["recovered"], months[-1]["recovered"]
        if curr > prev:
            trend = "Recovery is up versus the prior month."
        elif curr < prev:
            trend = "Recovery is down versus the prior month."
        else:
            trend = "Recovery is flat versus the prior month."
    return (
        f"We have recovered {_money(data['recovered_this_month'])} this month and "
        f"{_money(data['recovered_total'])} in total, with "
        f"{_money(data['outstanding_total'])} still outstanding across "
        f"{data['open_claims']} open claims. {trend} "
        f"The strongest hospital so far is {top_hospital}, and the biggest-paying "
        f"payer is {top_payer}. {data['overdue_claims']} claim(s) are past their "
        "appeal deadline and need attention."
    ).strip()
