# PSYCHOBOS

Document intelligence and Retrieval-Augmented Generation (RAG) monorepo:

```text
React + Vite (apps/web)  -->  FastAPI (apps/api)  -->  RAG Package  -->  LangChain  -->  Qdrant + Gemini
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
│   └── decisions/      # ADRs (monorepo layout, Vercel deployment)
├── scripts/            # Local dev helper scripts
├── docker-compose.yml  # Optional local Qdrant server mode
├── package.json        # Root npm workspace scripts
├── pyproject.toml      # Root uv Python project configuration
├── uv.lock             # Locked Python dependencies
└── vercel.json         # Root Vercel SPA deployment config (apps/web)
```

## Local Development

### Prerequisites
- Python 3.11+ (target 3.12; see implementation notes if running 3.14) and `uv`
- Node.js 20+ and `npm`

### 1. Install dependencies

```powershell
uv sync
npm install
```

### 2. Configure environment

- **Backend:** Copy `.env.example` to `.env` and set `GOOGLE_API_KEY` and `GEMINI_CHAT_MODEL`.
- **Frontend (optional for local dev):** Copy `apps/web/.env.example` to `apps/web/.env`. Leave `VITE_API_BASE_URL` empty locally to use the Vite dev proxy to `http://127.0.0.1:8000`.

> Never put `GOOGLE_API_KEY` or `QDRANT_API_KEY` in `apps/web/.env` or any `VITE_*` variable.

### 3. Optional: Qdrant via Docker Compose

Required if you want concurrent access between the CLI and the API server:

```powershell
docker compose up -d
```

Then set `QDRANT_MODE=server` in `.env`.

### 4. Run backend & frontend

```powershell
# Terminal 1 — FastAPI (http://127.0.0.1:8000, docs at /docs)
npm run dev:api

# Terminal 2 — React + Vite (http://localhost:5173)
npm run dev:web
```

Or launch both windows via `./scripts/dev.ps1`.

### 5. CLI commands

```powershell
uv run psychobos ingest ./docs --tag onboarding
uv run psychobos query "How does ingestion work?" --top-k 5
uv run psychobos docs list
uv run psychobos docs delete <doc_id>
```

## Verification Commands

```powershell
# Backend
uv run ruff check .
uv run pytest -v

# Frontend
npm run typecheck:web
npm run lint:web
npm run build:web
```

## Docs

- [Architecture overview](docs/architecture/overview.md)
- [REST API contract](docs/api/endpoints.md)
- [ADR 0001: Monorepo structure](docs/decisions/0001-monorepo-structure.md)
- [ADR 0002: Vercel deployment strategy](docs/decisions/0002-vercel-deployment.md)
