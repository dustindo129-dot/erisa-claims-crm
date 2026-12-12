from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models, security
from app.db import Base, get_db
from app.ingest import importer
from app.main import app

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


@pytest.fixture(scope="session")
def engine():
    eng = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(eng)
    Session = sessionmaker(bind=eng)
    db = Session()
    db.add(
        models.User(
            email="demo@erisarecovery.com",
            name="Demo Analyst",
            hashed_password=security.hash_password("erisa1234"),
        )
    )
    db.commit()
    files = {
        kind: (DATA_DIR / name).read_text(encoding="utf-8-sig")
        for kind, name in [
            ("accounts", "accounts.csv"),
            ("claims", "claims.csv"),
            ("payments", "payments.csv"),
            ("activities", "activities.csv"),
        ]
    }
    importer.import_csv_files(db, files, label="test seed", user_id=None)
    db.close()
    return eng


@pytest.fixture
def db(engine):
    Session = sessionmaker(bind=engine)
    s = Session()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture
def client(engine):
    Session = sessionmaker(bind=engine)

    def override():
        s = Session()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def token(client):
    r = client.post(
        "/api/auth/login",
        data={"username": "demo@erisarecovery.com", "password": "erisa1234"},
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture
def auth_headers(token):
    return {"Authorization": f"Bearer {token}"}
