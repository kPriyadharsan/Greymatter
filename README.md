# Grey Matter — AI Agent Orchestration Playground

<p>
  <img src="frontend/public/grey-matter-logo.svg" alt="Grey Matter" width="220" />
</p>

**Understand how AI agents think, coordinate and execute.**

Explore AI agent orchestration, multi-step workflows, tool coordination and sandbox security through interactive demonstrations — built with **React + Vite + TypeScript** on the frontend and **Python 3.12 + FastAPI** on the backend.

> **Important:** All workflows use **deterministic demonstration workers** and sample data for learning and experimentation. No paid LLM APIs, API keys, or databases are required.

## Features

1. **Sequential orchestration** — `Task 1 -> Task 2 -> Task 3 -> Final result`
2. **Parallel orchestration** — Concurrent independent workers via `asyncio.gather()` with isolated failure handling
3. **Conditional orchestration** — Input validation and keyword/hint branching (`coding`, `ai`, `general`)
4. **Loop & retry orchestration** — Bounded retries (`max_attempts <= 3`) with clean exhaustion handling
5. **Human-in-the-loop orchestration** — Stateless checkpoint returning pending state to the client for explicit Approve/Reject continuation
6. **Combined workflow** — Conditional routing → parallel fan-out → aggregation → bounded validation → final report
7. **Sandbox policy simulator** — Interactive least-privilege allow/deny evaluator (never executes arbitrary code)

## Architecture

```text
Browser (React + Vite SPA)
        │  HTTPS JSON via VITE_API_BASE_URL
        ▼
FastAPI Backend (backend/app/main.py -> app)
        │
        ├── app/orchestration/*   (6 deterministic async patterns)
        ├── app/sandbox/*         (declarative policy simulator)
        └── app/core/*            (Pydantic settings, CORS, safe errors)
```

## Project Structure

- `frontend/` — Standalone Vite + React + TypeScript SPA (Vercel Root Directory: `frontend`)
- `backend/` — Standalone Python 3.12 + FastAPI API (Vercel Root Directory: `backend`)
- `docs/` — Architecture, orchestration, API, environment variables, security, and Vercel deployment guides

See [docs/ENVIRONMENT_VARIABLES.md](docs/ENVIRONMENT_VARIABLES.md) for the complete reference of active frontend/backend variables and reserved optional integrations.

## Local Development

### Backend

```bash
cd backend
cp .env.example .env
uv sync --python 3.12
uv run uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI docs: `http://localhost:8000/docs`

### Frontend

```bash
cd frontend
cp .env.example .env
npm ci
npm run dev
```

App URL: `http://localhost:5173`

## Verification Commands

```bash
# Backend
cd backend
uv run ruff check .
uv run pytest -v

# Frontend
cd frontend
npm run typecheck
npm run lint
npm run build
```

## Deployment

See [docs/VERCEL_DEPLOYMENT.md](docs/VERCEL_DEPLOYMENT.md) for configuring two independent Vercel projects (`frontend/` and `backend/`).
