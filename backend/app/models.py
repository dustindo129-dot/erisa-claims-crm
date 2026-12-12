"""SQLAlchemy ORM models.

Design notes that encode the business rules:

* A claim's identity is (account_id, claim_number) because the same claim
  number can belong to different hospitals. Hospitals re-send claims, so each
  import is stored as a ClaimVersion and the newest-by-source timestamp wins
  as the canonical Claim row.
* Payments are the only source of truth for money received. The CSV `status`
  column and call notes are treated as unreliable.
* Activities can be corrected; the original is kept and marked superseded so
  we never lose the audit trail of who said what.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

# Canonical workflow statuses an analyst can set.
CLAIM_STATUSES = [
    "New",
    "In Review",
    "Appealed",
    "Denied",
    "Denied - Final",
    "Paid",
]
CLOSED_STATUSES = {"Denied - Final"}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String, unique=True, index=True)
    name: Mapped[str] = mapped_column(String)
    hashed_password: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class Account(Base):
    __tablename__ = "accounts"

    account_id: Mapped[str] = mapped_column(String, primary_key=True)
    hospital_name: Mapped[str] = mapped_column(String)
    city: Mapped[str | None] = mapped_column(String, nullable=True)
    state: Mapped[str | None] = mapped_column(String, nullable=True)


class Payer(Base):
    __tablename__ = "payers"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Case/whitespace-folded key used to group dirty payer names together.
    key: Mapped[str] = mapped_column(String, unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String)


class Claim(Base):
    __tablename__ = "claims"
    __table_args__ = (
        UniqueConstraint("account_id", "claim_number", name="uq_claim_identity"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.account_id"), index=True)
    claim_number: Mapped[str] = mapped_column(String, index=True)  # normalized
    patient_ref: Mapped[str | None] = mapped_column(String, nullable=True)
    payer_id: Mapped[int | None] = mapped_column(ForeignKey("payers.id"), nullable=True)

    date_of_service: Mapped[date | None] = mapped_column(Date, nullable=True)
    billed_amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    expected_amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    denial_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    denial_received_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    denial_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, default="New")
    next_follow_up: Mapped[date | None] = mapped_column(Date, nullable=True)

    # The created_at reported inside the CSV; used to pick the newest version.
    source_created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utcnow, onupdate=_utcnow
    )

    account: Mapped[Account] = relationship()
    payer: Mapped[Payer | None] = relationship()
    versions: Mapped[list["ClaimVersion"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )
    payments: Mapped[list["Payment"]] = relationship(back_populates="claim")
    activities: Mapped[list["Activity"]] = relationship(back_populates="claim")
    status_changes: Mapped[list["StatusChange"]] = relationship(back_populates="claim")


class ClaimVersion(Base):
    """One imported snapshot of a claim. We keep every re-send for history."""

    __tablename__ = "claim_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id"), index=True)
    import_batch_id: Mapped[int | None] = mapped_column(
        ForeignKey("import_batches.id"), nullable=True
    )

    payer_name_raw: Mapped[str | None] = mapped_column(String, nullable=True)
    date_of_service: Mapped[date | None] = mapped_column(Date, nullable=True)
    billed_amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    expected_amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    denial_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    denial_received_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    denial_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str | None] = mapped_column(String, nullable=True)
    next_follow_up: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    claim: Mapped[Claim] = relationship(back_populates="versions")


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    # reference is the dedup key: the same reference = the same payment.
    reference: Mapped[str] = mapped_column(String, unique=True, index=True)
    claim_id: Mapped[int | None] = mapped_column(
        ForeignKey("claims.id"), nullable=True, index=True
    )
    account_id: Mapped[str] = mapped_column(String, index=True)
    claim_number: Mapped[str] = mapped_column(String, index=True)
    payment_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    amount: Mapped[float] = mapped_column(Numeric(12, 2))
    import_batch_id: Mapped[int | None] = mapped_column(
        ForeignKey("import_batches.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    claim: Mapped[Claim | None] = relationship(back_populates="payments")


class Activity(Base):
    __tablename__ = "activities"

    id: Mapped[int] = mapped_column(primary_key=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id"), index=True)
    activity_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    type: Mapped[str] = mapped_column(String)  # Call / Email / Chat / Note
    author: Mapped[str | None] = mapped_column(String, nullable=True)
    note: Mapped[str] = mapped_column(Text)

    # Correction trail: a corrected entry points back at the original, and the
    # original is flagged superseded so it stays visible but clearly replaced.
    corrected_from_id: Mapped[int | None] = mapped_column(
        ForeignKey("activities.id"), nullable=True
    )
    is_superseded: Mapped[bool] = mapped_column(Boolean, default=False)

    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    claim: Mapped[Claim] = relationship(back_populates="activities")


class StatusChange(Base):
    __tablename__ = "status_changes"

    id: Mapped[int] = mapped_column(primary_key=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id"), index=True)
    from_status: Mapped[str | None] = mapped_column(String, nullable=True)
    to_status: Mapped[str] = mapped_column(String)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    changed_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    changed_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)

    claim: Mapped[Claim] = relationship(back_populates="status_changes")


class ImportBatch(Base):
    __tablename__ = "import_batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String)
    imported_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    imported_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    # JSON string: per-file counts, dedup results and anomalies found.
    summary_json: Mapped[str | None] = mapped_column(Text, nullable=True)
