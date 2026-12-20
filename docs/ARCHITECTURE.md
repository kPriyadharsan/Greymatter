# Architecture

## Overview

Agent Flow Playground intentionally separates the UI and API into two independently deployable applications inside one Git repository:

- **`frontend/`** — React 18, Vite 6, TypeScript 5 SPA deployed as static assets.
- **`backend/`** — Python 3.12, FastAPI, Pydantic v2 stateless API deployed as Vercel Python Functions.

## Request & Data Flow

1. User interacts with the React UI (`DashboardPage`, `PlaygroundPage`, or `SandboxPage`).
2. Every network request goes through a single typed client (`frontend/src/services/api.ts`) using `VITE_API_BASE_URL`.
3. The FastAPI app (`backend/app/main.py`) validates inputs via Pydantic (`extra="forbid"`), enforces CORS allowlists, runs the requested deterministic workflow inside `asyncio.wait_for(...)` timeouts, and returns a normalized `WorkflowRunResponse`.
4. Learning progress and recent run summaries are saved in browser `localStorage` purely for convenience and are clearly labeled as browser-local.

## State Management & Serverless Boundaries

- The backend stores **no** in-memory workflow sessions, approval queues, or background tasks.
- The **Human-in-the-Loop** demo pauses by returning a `PendingApprovalPayload` to the frontend. When the user clicks **Approve** or **Reject**, the frontend sends that validated payload back to `POST /api/v1/workflows/human-approval/resume`.
- This guarantees correctness even when consecutive requests land on completely different Vercel serverless instances.
- For production systems with real side effects, replace client-round-tripped checkpoints with server-side database storage (e.g., PostgreSQL), authenticated reviewer identity, idempotency keys, and signed audit logs.
