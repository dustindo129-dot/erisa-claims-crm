"""Seed a fresh database: create tables, add analyst logins, load sample CSVs.

Run from the backend/ directory:

    python -m app.seed

This drops and recreates all tables so you always start from an empty
database, then imports the four CSVs in ../data.
"""
from __future__ import annotations

from pathlib import Path

from .db import Base, SessionLocal, engine
from . import models, security
from .ingest import importer

# (display name, email) for the analysts in the sample data, plus a demo login.
ANALYSTS = [
    ("K. Nguyen", "knguyen@erisarecovery.com"),
    ("M. Chen", "mchen@erisarecovery.com"),
    ("T. Brooks", "tbrooks@erisarecovery.com"),
    ("J. Alvarez", "jalvarez@erisarecovery.com"),
    ("R. Patel", "rpatel@erisarecovery.com"),
    ("Demo Analyst", "demo@erisarecovery.com"),
]
DEFAULT_PASSWORD = "erisa1234"

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
FILES = {
    "accounts": "accounts.csv",
    "claims": "claims.csv",
    "payments": "payments.csv",
    "activities": "activities.csv",
}


def seed() -> None:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        for name, email in ANALYSTS:
            db.add(
                models.User(
                    email=email,
                    name=name,
                    hashed_password=security.hash_password(DEFAULT_PASSWORD),
                )
            )
        db.commit()

        files = {}
        for kind, filename in FILES.items():
            path = DATA_DIR / filename
            if path.exists():
                files[kind] = path.read_text(encoding="utf-8-sig")
            else:
                print(f"  WARNING: {path} not found, skipping")

        batch, report = importer.import_csv_files(
            db, files, label="Seed: sample data", user_id=None
        )
    finally:
        db.close()

    print("Seed complete.")
    print(f"  Analysts: {len(ANALYSTS)} (password for all: {DEFAULT_PASSWORD!r})")
    print(f"  Import summary: {report.as_dict()}")


if __name__ == "__main__":
    seed()
