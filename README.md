# PSYCHOBOS

Document intelligence and Retrieval-Augmented Generation (RAG) monorepo:

```text
React + Vite (apps/web)  -->  FastAPI (apps/api)  -->  RAG Package  -->  LangChain  -->  Zilliz Cloud + Gemini
```

## Monorepo Layout

```text
psychobos/
├── apps/
│   ├── web/            # React 19 + Vite + TypeScript + Tailwind CSS frontend
│   └── api/            # FastAPI backend, RAG package, CLI, Vercel entrypoint, tests
├── packages/
│   └── shared/         # Reserved for shared OpenAPI/TypeScript contracts
├── docs/
│   ├── architecture/   # System architecture and known limitations
│   ├── api/            # REST & SSE API contract
│   └── decisions/      # ADRs (monorepo, Vercel, multi-tenancy, Zilliz-only)
├── scripts/            # Local dev helper scripts
├── package.json        # Root npm workspace scripts
├── pyproject.toml      # Root uv Python project configuration (Python 3.12)
├── uv.lock             # Locked Python dependencies
└── vercel.json         # Root Vercel SPA deployment config (apps/web)
```

## Local Development

### Prerequisites
- Python **3.12** and `uv`
- Node.js 20+ and `npm`
- A **Zilliz Cloud** Free cluster (public endpoint URI + API token)
- A **Google AI Studio** Gemini API key + active chat model ID

### 1. Install dependencies

```powershell
uv sync
npm install
```

### 2. Configure environment

- **Backend:** Ensure `.env` (copied from `.env.example`) has:
  - `GOOGLE_API_KEY`, `GEMINI_CHAT_MODEL`, `GEMINI_EMBEDDING_MODEL`, `GEMINI_EMBEDDING_DIM`
  - `ZILLIZ_CLOUD_URI`, `ZILLIZ_CLOUD_TOKEN`, `MILVUS_COLLECTION_NAME`
  - `DATABASE_URL` (Neon pooled URL) and `DATABASE_URL_DIRECT` (Neon direct URL)

### 3. Run database migrations (Neon PostgreSQL)

```powershell
uv run alembic upgrade head
uv run alembic current
uv run alembic history
```

*(Optional)* If Zilliz Cloud already contains indexed documents created before PostgreSQL was added, run the idempotent metadata backfill:

```powershell
uv run psychobos db backfill
```

### 4. Run backend & frontend

```powershell
# Terminal 1 — FastAPI (http://127.0.0.1:8000, docs at /docs)
npm run dev:api

# Terminal 2 — React + Vite (http://localhost:5173)
npm run dev:web
```

Or launch both windows via `./scripts/dev.ps1`.

### 4. CLI commands

```powershell
uv run psychobos ingest ./docs --tag onboarding
uv run psychobos query "How does ingestion work?" --top-k 5
uv run psychobos docs list
uv run psychobos docs delete <doc_id>
```

## Verification Commands

```powershell
# Backend offline tests & linting (uses FakeMilvusClient, zero cloud calls)
uv run ruff check .
uv run pytest apps/api/tests/unit apps/api/tests/api -v

# Live Zilliz Cloud + Gemini integration tests (requires real values in .env)
uv run pytest apps/api/tests/integration/test_live_zilliz.py -v -rs

# Frontend
npm run typecheck:web
npm run lint:web
npm run build:web
```

- **Embedding batching & rate limiting:** Configured via `GEMINI_EMBEDDING_BATCH_SIZE` (`100` max), `GEMINI_EMBEDDING_MAX_CONCURRENCY` (`1`), `GEMINI_EMBEDDING_MAX_RETRIES` (`3`), `GEMINI_EMBEDDING_REQUESTS_PER_MINUTE` (`60`), and `GEMINI_EMBEDDING_MAX_RETRY_SECONDS` (`60`). The limiter is **process-local** (protects a single running worker, not a distributed quota manager across serverless instances). On Gemini free-tier quota exhaustion, uploads return HTTP `429` (`GEMINI_RATE_LIMITED`) with `retry_after_seconds` and mark the document `failed` so retry is safe and idempotent.

## Docs

- [Architecture overview](docs/architecture/overview.md)
- [REST API contract](docs/api/endpoints.md)
- [ADR 0001: Monorepo structure](docs/decisions/0001-monorepo-structure.md)
- [ADR 0002: Vercel deployment strategy](docs/decisions/0002-vercel-deployment.md)
- [ADR 0003: Document identity & multi-tenancy](docs/decisions/0003-document-identity-multitenancy.md)
- [ADR 0004: Zilliz-only vector storage](docs/decisions/0004-zilliz-only-storage.md)
- [ADR 0005: Neon PostgreSQL persistence](docs/decisions/0005-neon-postgresql-persistence.md)
