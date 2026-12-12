# ERISA Recovery — Mini Claims CRM

[![CI](https://github.com/dustindo129-dot/erisa-claims-crm/actions/workflows/ci.yml/badge.svg)](https://github.com/dustindo129-dot/erisa-claims-crm/actions/workflows/ci.yml)

A small claims CRM for ERISA Recovery's analysts: sign in, import the weekly
hospital files, work a prioritized queue, open a claim to see its full history
and payments, log and correct work, move a claim through its lifecycle, and
read a recovery dashboard — with two AI features (a per-claim summary and a
dashboard narrative) that run against any OpenAI-compatible model server.

**Stack:** React + TypeScript (Vite) · FastAPI · SQLite (SQLAlchemy) · OpenAI-compatible LLM

---

## Quick start

You need Python 3.11+ and Node 18+. Two terminals.

### 1. Backend (API + database, loads the sample data)

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
python -m app.seed                       # creates an empty DB and loads data/*.csv
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173** and sign in with:

| Email | Password |
|---|---|
| `demo@erisarecovery.com` | `erisa1234` |

(The five sample analysts — `knguyen@`, `mchen@`, `tbrooks@`, `jalvarez@`,
`rpatel@erisarecovery.com` — share the same password.)

That's it. Re-running `python -m app.seed` always rebuilds a clean database
from the sample files.

---

## AI features

The two AI features (claim summary, dashboard narrative) call an
**OpenAI-compatible** Chat Completions server. Nothing is hardcoded — the app
reads three environment variables:

```
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=llama3.1
LLM_API_KEY=not-needed-for-local
```

Copy `.env.example` to `backend/.env` (or export the vars) and point them at
[Ollama](https://ollama.com), [LM Studio](https://lmstudio.ai), vLLM, or OpenAI.

**If no model server is reachable, the app still works**: it returns a
deterministic, computed summary built from the claim's own data and clearly
labels it as a fallback. This keeps the app fully usable for review without any
model running.

---

## Importing new weekly files

Hospitals send new files in the same format every week. From **Import claims**
in the app, upload any of `accounts.csv`, `claims.csv`, `payments.csv`,
`activities.csv`. The importer:

- collapses re-sent claims to one record (newest version wins, all versions kept),
- de-duplicates payments by reference,
- normalizes dirty dates, money and payer names,
- and reports every data problem it found.

The same code path loads the sample data at seed time, so imports of unseen
files behave identically.

---

## Tests

```bash
cd backend
pytest
```

Covers data cleaning, claim versioning and payment de-duplication, the appeal
deadline and paid/outstanding derivations, work-queue ordering, auth, the AI
prompt-injection fallback, and the live OpenAI-compatible path (via a mock
server, so the `source: "llm"` branch is exercised without downloading a model).

CI runs the backend tests and the frontend type-check/build on every push via
[GitHub Actions](.github/workflows/ci.yml).

---

## Project layout

```
backend/
  app/
    main.py          FastAPI app + routers
    config.py        env-driven settings (incl. LLM_*)
    models.py        SQLAlchemy models
    services.py      derived business rules (deadlines, paid state, queue order)
    security.py      JWT + bcrypt
    ingest/          CSV cleaning + import pipeline
    ai/              OpenAI-compatible client, prompts, summaries + fallbacks
    routers/         auth, claims, dashboard, imports, meta
    seed.py          empty DB -> users -> load data/*.csv
  tests/
frontend/
  src/
    pages/           Login, Queue, ClaimDetail, Dashboard, Import
    components/       Layout + shared UI
    api.ts, auth.tsx, types.ts
data/                the four sample CSVs
DECISIONS.md         data problems, assumptions, and future work
```

See [DECISIONS.md](DECISIONS.md) for the data issues found and the choices made.

---

## Security / HIPAA notes

- All data endpoints require a JWT; passwords are bcrypt-hashed.
- Every analyst action (activity, correction, status change) is attributed to
  the signed-in user and kept as an audit trail.
- Claim notes are treated as untrusted input to the LLM: they are clearly
  delimited and the system prompt forbids following instructions inside them,
  defusing the prompt-injection planted in the sample data.
- The data is fictional, but it is handled as if it were real PHI.
