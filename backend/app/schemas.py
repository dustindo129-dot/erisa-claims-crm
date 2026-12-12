"""Pydantic request/response models.

Money is exposed as float for a simple frontend; it is stored as Numeric in
the database. Dates serialize as ISO strings.
"""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel


class UserOut(BaseModel):
    id: int
    email: str
    name: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ClaimSummary(BaseModel):
    id: int
    account_id: str
    hospital_name: str | None = None
    claim_number: str
    patient_ref: str | None = None
    payer: str | None = None
    status: str
    denial_reason: str | None = None
    denial_received_date: date | None = None
    appeal_deadline: date | None = None
    days_until_deadline: int | None = None
    next_follow_up: date | None = None
    expected_amount: float | None = None
    paid_amount: float = 0.0
    outstanding_amount: float | None = None
    is_paid: bool = False
    is_partially_paid: bool = False
    version_count: int = 1


class ActivityOut(BaseModel):
    id: int
    activity_date: date | None = None
    type: str
    author: str | None = None
    note: str
    is_superseded: bool = False
    corrected_from_id: int | None = None
    created_at: datetime


class PaymentOut(BaseModel):
    id: int
    reference: str
    payment_date: date | None = None
    amount: float
    linked: bool = True


class StatusChangeOut(BaseModel):
    id: int
    from_status: str | None = None
    to_status: str
    reason: str | None = None
    changed_by: str | None = None
    changed_at: datetime


class ClaimVersionOut(BaseModel):
    id: int
    status: str | None = None
    expected_amount: float | None = None
    denial_received_date: date | None = None
    source_created_at: datetime | None = None
    created_at: datetime


class ClaimDetail(ClaimSummary):
    date_of_service: date | None = None
    billed_amount: float | None = None
    denial_date: date | None = None
    patient_ref: str | None = None
    activities: list[ActivityOut] = []
    payments: list[PaymentOut] = []
    status_changes: list[StatusChangeOut] = []
    versions: list[ClaimVersionOut] = []


class ActivityCreate(BaseModel):
    type: str
    note: str
    activity_date: date | None = None


class ActivityCorrect(BaseModel):
    type: str | None = None
    note: str
    activity_date: date | None = None


class StatusChangeRequest(BaseModel):
    to_status: str
    reason: str | None = None


class ImportBatchOut(BaseModel):
    id: int
    label: str
    imported_at: datetime
    summary: dict


class DashboardBucket(BaseModel):
    label: str
    recovered: float
    outstanding: float = 0.0
    claim_count: int = 0


class DashboardOut(BaseModel):
    recovered_this_month: float
    recovered_total: float
    outstanding_total: float
    open_claims: int
    paid_claims: int
    overdue_claims: int
    by_month: list[DashboardBucket]
    by_hospital: list[DashboardBucket]
    by_payer: list[DashboardBucket]


class AITextOut(BaseModel):
    text: str
    source: str  # "llm" or "fallback"
    model: str | None = None
