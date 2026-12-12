from __future__ import annotations

from sqlalchemy import func, select

from app import models


def _claim(db, account_id, claim_number):
    return db.scalar(
        select(models.Claim).where(
            models.Claim.account_id == account_id,
            models.Claim.claim_number == claim_number,
        )
    )


def test_resent_claims_collapse_to_one_identity(db):
    # 437517A / 437517a are one claim with two stored versions.
    claim = _claim(db, "H07", "437517A")
    assert claim is not None
    versions = db.scalar(
        select(func.count()).where(models.ClaimVersion.claim_id == claim.id)
    )
    assert versions == 2


def test_newest_version_wins(db):
    # 1895285 was re-sent; the newest-by-source-timestamp version is canonical.
    claim = _claim(db, "H02", "1895285")
    assert claim is not None
    # Newer row (created 2026-07-14) was status 'Appealed' with expected 6588.13.
    assert claim.status == "Appealed"
    assert float(claim.expected_amount) == 6588.13


def test_duplicate_payments_are_deduped(db):
    # PMT-243161 appears three times (incl. a lowercased variant) -> one row.
    count = db.scalar(
        select(func.count()).where(models.Payment.reference == "PMT-243161")
    )
    assert count == 1


def test_distinct_partial_payments_are_kept(db):
    # H03 8148451 has two genuine partial payments with different references.
    claim = _claim(db, "H03", "8148451")
    payments = db.scalars(
        select(models.Payment).where(models.Payment.claim_id == claim.id)
    ).all()
    assert len(payments) == 2


def test_dirty_payers_grouped(db):
    # 'Summit Benefits Group', 'SUMMIT BENEFITS GROUP', 'Summit Benefits Group '
    # all collapse to a single payer row.
    payers = db.scalars(
        select(models.Payer).where(models.Payer.key == "summit benefits group")
    ).all()
    assert len(payers) == 1
