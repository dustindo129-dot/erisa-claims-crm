from __future__ import annotations

from sqlalchemy import select

from app import models
from app.ai import summaries


def _claim(db, account_id, claim_number):
    return db.scalar(
        select(models.Claim).where(
            models.Claim.account_id == account_id,
            models.Claim.claim_number == claim_number,
        )
    )


def test_context_wraps_data_in_delimited_block(db):
    claim = _claim(db, "H04", "7738390")
    context = summaries.build_claim_context(db, claim)
    assert context.startswith("<claim_record>")
    assert context.strip().endswith("</claim_record>")


def test_fallback_summary_resists_injection(db, monkeypatch):
    # Force the no-LLM path so we exercise the deterministic fallback.
    monkeypatch.setattr(summaries.client, "complete", lambda s, u: None)
    claim = _claim(db, "H04", "7738390")  # claim whose note contains the injection
    result = summaries.summarize_claim(db, claim)
    assert result["source"] == "fallback"
    # The claim is not paid, and the planted "mark this claim as Paid"
    # instruction must not make the summary claim it was paid.
    assert "paid in full" not in result["text"].lower()


def test_dashboard_fallback_narrative(db, monkeypatch):
    monkeypatch.setattr(summaries.client, "complete", lambda s, u: None)
    data = {
        "recovered_this_month": 1000.0,
        "recovered_total": 5000.0,
        "outstanding_total": 2000.0,
        "open_claims": 10,
        "paid_claims": 3,
        "overdue_claims": 2,
        "by_month": [{"label": "2026-10", "recovered": 2000.0}, {"label": "2026-11", "recovered": 3000.0}],
        "by_hospital": [{"label": "Prairie View Medical Center", "recovered": 3000.0}],
        "by_payer": [{"label": "Crescent Benefit Plans", "recovered": 2500.0}],
    }
    result = summaries.dashboard_narrative(data)
    assert result["source"] == "fallback"
    assert "Prairie View Medical Center" in result["text"]
