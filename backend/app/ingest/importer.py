"""Import service: load the hospital CSVs into the database.

Reused by both the seed script and the upload endpoint, so the app can ingest
the weekly files it hasn't seen yet, not just the sample. Every import records
what it did (counts, dedup, anomalies) on an ImportBatch for observability.
"""
from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from . import cleaning


@dataclass
class ImportReport:
    accounts: dict = field(default_factory=lambda: {"inserted": 0, "updated": 0})
    claims: dict = field(
        default_factory=lambda: {
            "rows": 0,
            "new_claims": 0,
            "versions": 0,
            "resends": 0,
        }
    )
    payments: dict = field(
        default_factory=lambda: {
            "rows": 0,
            "inserted": 0,
            "duplicates": 0,
            "skipped": 0,
        }
    )
    activities: dict = field(
        default_factory=lambda: {"rows": 0, "inserted": 0, "orphaned": 0}
    )
    anomalies: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "accounts": self.accounts,
            "claims": self.claims,
            "payments": self.payments,
            "activities": self.activities,
            "anomalies": self.anomalies,
        }


def _rows(text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(text)))


def _get_or_create_payer(db: Session, raw: str | None, cache: dict) -> models.Payer | None:
    key, display = cleaning.normalize_payer(raw)
    if key in cache:
        return cache[key]
    payer = db.scalar(select(models.Payer).where(models.Payer.key == key))
    if payer is None:
        payer = models.Payer(key=key, display_name=display)
        db.add(payer)
        db.flush()
    cache[key] = payer
    return payer


def import_accounts(db: Session, text: str, report: ImportReport) -> None:
    for row in _rows(text):
        account_id = (row.get("account_id") or "").strip()
        if not account_id:
            continue
        existing = db.get(models.Account, account_id)
        name = (row.get("hospital_name") or "").strip()
        city = (row.get("city") or "").strip() or None
        state = (row.get("state") or "").strip() or None
        if existing:
            existing.hospital_name = name or existing.hospital_name
            existing.city = city or existing.city
            existing.state = state or existing.state
            report.accounts["updated"] += 1
        else:
            db.add(
                models.Account(
                    account_id=account_id, hospital_name=name, city=city, state=state
                )
            )
            report.accounts["inserted"] += 1
    db.flush()


def _check_claim_anomalies(
    label: str,
    dos: date | None,
    denial_date: date | None,
    denial_received: date | None,
    denial_recv_issue: str | None,
    report: ImportReport,
) -> None:
    if denial_recv_issue:
        report.anomalies.append(
            f"{label}: denial_received_date unusable ({denial_recv_issue}); "
            "appeal deadline cannot be computed"
        )
    elif denial_received is None:
        report.anomalies.append(
            f"{label}: missing denial_received_date; appeal deadline unknown"
        )
    if dos and denial_date and denial_date < dos:
        report.anomalies.append(
            f"{label}: denial_date {denial_date} is before date_of_service {dos}"
        )
    if denial_date and denial_received and denial_received < denial_date:
        report.anomalies.append(
            f"{label}: denial_received_date {denial_received} is before "
            f"denial_date {denial_date}"
        )


def import_claims(
    db: Session, text: str, report: ImportReport, batch: models.ImportBatch | None
) -> None:
    payer_cache: dict = {}
    for row in _rows(text):
        report.claims["rows"] += 1
        account_id = (row.get("account_id") or "").strip()
        claim_number = cleaning.normalize_claim_number(row.get("claim_number"))
        if not account_id or not claim_number:
            report.anomalies.append("claim row skipped: missing account or claim number")
            continue

        label = f"{account_id} {claim_number}"
        payer = _get_or_create_payer(db, row.get("payer_name"), payer_cache)
        dos, _ = cleaning.parse_date(row.get("date_of_service"))
        denial_date, _ = cleaning.parse_date(row.get("denial_date"))
        denial_received, dr_issue = cleaning.parse_date(row.get("denial_received_date"))
        next_follow_up, _ = cleaning.parse_date(row.get("next_follow_up"))
        source_created = cleaning.parse_datetime(row.get("created_at"))

        values = dict(
            patient_ref=(row.get("patient_ref") or "").strip() or None,
            payer_id=payer.id if payer else None,
            date_of_service=dos,
            billed_amount=cleaning.parse_money(row.get("billed_amount")),
            expected_amount=cleaning.parse_money(row.get("expected_amount")),
            denial_date=denial_date,
            denial_received_date=denial_received,
            denial_reason=(row.get("denial_reason") or "").strip() or None,
            status=(row.get("status") or "New").strip() or "New",
            next_follow_up=next_follow_up,
            source_created_at=source_created,
        )

        _check_claim_anomalies(
            label, dos, denial_date, denial_received, dr_issue, report
        )

        claim = db.scalar(
            select(models.Claim).where(
                models.Claim.account_id == account_id,
                models.Claim.claim_number == claim_number,
            )
        )
        if claim is None:
            claim = models.Claim(
                account_id=account_id, claim_number=claim_number, **values
            )
            db.add(claim)
            db.flush()
            report.claims["new_claims"] += 1
        else:
            report.claims["resends"] += 1
            # Newest-by-source-timestamp wins as canonical. A row with no
            # timestamp never overrides one that has a real timestamp.
            newer = source_created is not None and (
                claim.source_created_at is None
                or source_created >= claim.source_created_at
            )
            if newer:
                for k, v in values.items():
                    setattr(claim, k, v)

        db.add(
            models.ClaimVersion(
                claim_id=claim.id,
                import_batch_id=batch.id if batch else None,
                payer_name_raw=(row.get("payer_name") or "").strip() or None,
                date_of_service=values["date_of_service"],
                billed_amount=values["billed_amount"],
                expected_amount=values["expected_amount"],
                denial_date=values["denial_date"],
                denial_received_date=values["denial_received_date"],
                denial_reason=values["denial_reason"],
                status=values["status"],
                next_follow_up=values["next_follow_up"],
                source_created_at=values["source_created_at"],
            )
        )
        report.claims["versions"] += 1
    db.flush()


def _resolve_claim(db: Session, account_id: str, claim_number: str) -> models.Claim | None:
    return db.scalar(
        select(models.Claim).where(
            models.Claim.account_id == account_id,
            models.Claim.claim_number == claim_number,
        )
    )


def import_payments(
    db: Session, text: str, report: ImportReport, batch: models.ImportBatch | None
) -> None:
    # Track references seen in this batch so in-file duplicates are caught
    # before they are flushed to the database.
    seen: set[str] = set()
    for row in _rows(text):
        report.payments["rows"] += 1
        reference = cleaning.normalize_reference(row.get("reference"))
        amount = cleaning.parse_money(row.get("amount"))
        account_id = (row.get("account_id") or "").strip()
        claim_number = cleaning.normalize_claim_number(row.get("claim_number"))

        if not reference or amount is None:
            report.payments["skipped"] += 1
            report.anomalies.append(
                f"payment skipped: missing reference or amount ({row})"
            )
            continue

        # Dedup by reference: the same reference is the same payment, even if
        # it arrives several times (e.g. ' pmt-243161' vs 'PMT-243161').
        existing = reference in seen or db.scalar(
            select(models.Payment).where(models.Payment.reference == reference)
        )
        if existing:
            report.payments["duplicates"] += 1
            continue
        seen.add(reference)

        claim = _resolve_claim(db, account_id, claim_number)
        payment_date, _ = cleaning.parse_date(row.get("payment_date"))
        db.add(
            models.Payment(
                reference=reference,
                claim_id=claim.id if claim else None,
                account_id=account_id,
                claim_number=claim_number,
                payment_date=payment_date,
                amount=amount,
                import_batch_id=batch.id if batch else None,
            )
        )
        report.payments["inserted"] += 1
        if claim is None:
            report.anomalies.append(
                f"payment {reference} references unknown claim "
                f"{account_id} {claim_number} (kept, not linked)"
            )
    db.flush()


def import_activities(
    db: Session, text: str, report: ImportReport, batch: models.ImportBatch | None
) -> None:
    for row in _rows(text):
        report.activities["rows"] += 1
        account_id = (row.get("account_id") or "").strip()
        claim_number = cleaning.normalize_claim_number(row.get("claim_number"))
        claim = _resolve_claim(db, account_id, claim_number)
        if claim is None:
            report.activities["orphaned"] += 1
            report.anomalies.append(
                f"activity skipped: references unknown claim "
                f"{account_id} {claim_number}"
            )
            continue
        activity_date, _ = cleaning.parse_date(row.get("activity_date"))
        db.add(
            models.Activity(
                claim_id=claim.id,
                activity_date=activity_date,
                type=(row.get("type") or "Note").strip() or "Note",
                author=(row.get("author") or "").strip() or None,
                note=(row.get("note") or "").strip(),
            )
        )
        report.activities["inserted"] += 1
    db.flush()


# Map the known filenames to their importer. Order matters: accounts and
# claims must exist before payments/activities can link to them.
_FILE_ORDER = [
    ("accounts", import_accounts),
    ("claims", import_claims),
    ("payments", import_payments),
    ("activities", import_activities),
]


def import_csv_files(
    db: Session,
    files: dict[str, str],
    *,
    label: str,
    user_id: int | None = None,
) -> tuple[models.ImportBatch, ImportReport]:
    """Import a set of CSV texts keyed by kind ('accounts', 'claims', ...)."""
    report = ImportReport()
    batch = models.ImportBatch(label=label, imported_by_user_id=user_id)
    db.add(batch)
    db.flush()

    for kind, func in _FILE_ORDER:
        text = files.get(kind)
        if not text:
            continue
        if func in (import_accounts,):
            func(db, text, report)
        else:
            func(db, text, report, batch)

    batch.summary_json = json.dumps(report.as_dict())
    db.commit()
    return batch, report
