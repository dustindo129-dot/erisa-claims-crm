"""FastAPI application entrypoint."""
from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .db import Base, engine
from .routers import auth, claims, dashboard, imports, meta

logging.basicConfig(level=logging.INFO)

# Create tables on startup. Safe to call repeatedly; it only creates what's
# missing. The seed script does the same before loading data.
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="ERISA Recovery Claims CRM",
    version="1.0.0",
    description="Mini claims CRM: work queue, claim pages, recovery dashboard, AI summaries.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api_prefix = "/api"
app.include_router(auth.router, prefix=api_prefix)
app.include_router(claims.router, prefix=api_prefix)
app.include_router(dashboard.router, prefix=api_prefix)
app.include_router(imports.router, prefix=api_prefix)
app.include_router(meta.router, prefix=api_prefix)


@app.get("/health")
def health():
    return {"status": "ok"}
