"""Small reference endpoints the UI uses for dropdowns/filters."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models
from ..db import get_db
from ..deps import get_current_user

router = APIRouter(prefix="/meta", tags=["meta"])


@router.get("/statuses")
def statuses(_: models.User = Depends(get_current_user)):
    return models.CLAIM_STATUSES


@router.get("/accounts")
def accounts(db: Session = Depends(get_db), _: models.User = Depends(get_current_user)):
    rows = db.scalars(select(models.Account).order_by(models.Account.hospital_name)).all()
    return [
        {"account_id": a.account_id, "hospital_name": a.hospital_name, "city": a.city, "state": a.state}
        for a in rows
    ]
