"""Upload and import weekly CSV files; list past imports."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models, schemas
from ..db import get_db
from ..deps import get_current_user
from ..ingest import importer

router = APIRouter(prefix="/imports", tags=["imports"])


async def _read(file: UploadFile | None) -> str | None:
    if file is None:
        return None
    raw = await file.read()
    # utf-8-sig strips a BOM if the hospital export added one.
    return raw.decode("utf-8-sig")


@router.post("", response_model=schemas.ImportBatchOut)
async def upload_import(
    accounts: UploadFile | None = None,
    claims: UploadFile | None = None,
    payments: UploadFile | None = None,
    activities: UploadFile | None = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    files = {
        "accounts": await _read(accounts),
        "claims": await _read(claims),
        "payments": await _read(payments),
        "activities": await _read(activities),
    }
    files = {k: v for k, v in files.items() if v}
    if not files:
        raise HTTPException(status_code=422, detail="Upload at least one CSV file")

    label = "Upload: " + ", ".join(sorted(files))
    batch, report = importer.import_csv_files(db, files, label=label, user_id=user.id)
    return schemas.ImportBatchOut(
        id=batch.id,
        label=batch.label,
        imported_at=batch.imported_at,
        summary=report.as_dict(),
    )


@router.get("", response_model=list[schemas.ImportBatchOut])
def list_imports(db: Session = Depends(get_db), _: models.User = Depends(get_current_user)):
    batches = db.scalars(
        select(models.ImportBatch).order_by(models.ImportBatch.imported_at.desc())
    ).all()
    return [
        schemas.ImportBatchOut(
            id=b.id,
            label=b.label,
            imported_at=b.imported_at,
            summary=json.loads(b.summary_json) if b.summary_json else {},
        )
        for b in batches
    ]
