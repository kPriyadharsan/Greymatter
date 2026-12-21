# Grey Matter — AI Document Library & RAG Workspace

Document intelligence and Retrieval-Augmented Generation (RAG) monorepo — **Your knowledge, intelligently connected.** *(Zilliz collection `psychobos_documents` preserved for live vector compatibility.)*

```text
React + Vite (frontend/)  -->  FastAPI (backend/greymatter/)  -->  LangChain  -->  Zilliz Cloud + Gemini
```

## Monorepo Layout

```text
Greymatter/
├── frontend/             # React 19 + Vite + TypeScript + Tailwind CSS frontend (@greymatter/web)
├── backend/              # FastAPI backend, greymatter package, Alembic migrations, CLI, tests
│   ├── api/index.py      # ASGI export wrapper (greymatter.main:app)
│   ├── greymatter/       # Core FastAPI app, RAG pipeline, DB models/repos, auth, CLI
│   ├── migrations/       # Alembic migrations (0001–0004)
│   ├── tests/            # Unit, API, and live integration tests
│   ├── alembic.ini       # Alembic config (uses %(here)s/migrations)
│   ├── pyproject.toml    # uv project config (Python 3.12, [tool.vercel] entrypoint)
│   ├── uv.lock           # Locked Python dependencies
│   ├── .python-version   # Python 3.12 pin
│   └── vercel.json       # Backend Vercel config
├── packages/
│   └── shared/           # Reserved for shared OpenAPI/TypeScript contracts
├── docs/                 # Architecture, API, auth, and ADRs
├── scripts/              # Local dev helper scripts
├── package.json          # Root npm workspace (frontend, packages/*)
├── package-lock.json     # Root npm lockfile
├── .env.example          # Canonical backend env template (copy to .env)
└── vercel.json           # Root Vercel SPA fallback config (frontend/)
```

## Local Development

### Prerequisites
- Python **3.12** and `uv`
- Node.js 20+ and `npm`
- A **Zilliz Cloud** cluster (public endpoint URI + API token; collection `psychobos_documents`)
- A **Google AI Studio** Gemini API key + active chat model ID
- A **Neon PostgreSQL** database (`DATABASE_URL` pooled + `DATABASE_URL_DIRECT` direct)

### 1. Install dependencies

```powershell
uv sync --frozen --project backend --python 3.12
npm ci
```

### 2. Configure environment

- **Backend:** Root `.env` (copied from `.env.example`) holds `GOOGLE_API_KEY`, `GEMINI_CHAT_MODEL`, `GEMINI_EMBEDDING_MODEL`, `GEMINI_EMBEDDING_DIM`, `ZILLIZ_CLOUD_URI`, `ZILLIZ_CLOUD_TOKEN`, `MILVUS_COLLECTION_NAME=psychobos_documents` *(preserved for live 445-vector compatibility)*, `DATABASE_URL`, `DATABASE_URL_DIRECT`, Google OAuth credentials, and `SESSION_COOKIE_NAME=greymatter_session` / `CSRF_COOKIE_NAME=greymatter_csrf`.
- **Frontend:** `frontend/.env` (copied from `frontend/.env.example`) holds public `VITE_API_BASE_URL` (leave blank locally to use the Vite dev proxy) and `VITE_DEV_PROXY_TARGET=http://127.0.0.1:8000`.

### 3. Check database migrations (Neon PostgreSQL)

```powershell
uv run --project backend alembic -c backend/alembic.ini current
uv run --project backend alembic -c backend/alembic.ini heads
```

*(Only run `upgrade head` when intentionally applying pending migrations.)*

### 4. Run backend & frontend

```powershell
# Terminal 1 — FastAPI (http://127.0.0.1:8000, docs at /docs)
uv run --project backend greymatter serve --host 127.0.0.1 --port 8000 --reload

# Terminal 2 — React + Vite (http://localhost:5173)
npm run dev:web
```

> **Windows note:** Async Psycopg 3 requires `asyncio.SelectorEventLoop` on Windows. `greymatter serve` configures this automatically on `win32` (and uses `auto` on Linux/macOS/Vercel). If invoking `uvicorn` directly on Windows, pass `--loop asyncio:SelectorEventLoop`:
> `uv run uvicorn greymatter.main:app --host 127.0.0.1 --port 8000 --loop asyncio:SelectorEventLoop`

### 5. CLI commands

```powershell
uv run --project backend greymatter ingest ./docs --tag onboarding
uv run --project backend greymatter query "How does ingestion work?" --top-k 5
uv run --project backend greymatter docs list
uv run --project backend greymatter docs delete <doc_id>
```

## Verification Commands

```powershell
# Backend offline tests & linting (uses FakeMilvusClient, zero cloud calls)
uv run --project backend ruff check backend
uv run --project backend pytest backend/tests/unit backend/tests/api -v

# Live Zilliz Cloud + Gemini integration tests (requires real values in .env)
uv run --project backend pytest backend/tests/integration/test_live_zilliz.py -v -rs

# Frontend
npm run typecheck:web
npm run lint:web
npm run build:web
```

## Vercel Deployment (Two Independent Projects)

See [ADR 0002: Vercel deployment strategy](docs/decisions/0002-vercel-deployment.md) for configuring `Grey Matter Frontend` (`Root Directory: frontend`) and `Grey Matter Backend` (`Root Directory: backend`, `[tool.vercel] entrypoint = "greymatter.main:app"`).

## Docs

- [Architecture overview](docs/architecture/overview.md)
- [REST API contract](docs/api/endpoints.md)
- [ADR 0001: Monorepo structure](docs/decisions/0001-monorepo-structure.md)
- [ADR 0002: Vercel deployment strategy](docs/decisions/0002-vercel-deployment.md)
- [ADR 0003: Document identity & multi-tenancy](docs/decisions/0003-document-identity-multitenancy.md)
- [ADR 0004: Zilliz-only vector storage](docs/decisions/0004-zilliz-only-storage.md)
- [ADR 0005: Neon PostgreSQL persistence](docs/decisions/0005-neon-postgresql-persistence.md)
