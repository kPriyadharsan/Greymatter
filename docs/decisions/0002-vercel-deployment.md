# ADR 0002: Vercel Free-Tier Deployment Strategy

## Status
Accepted (configuration prepared; not yet deployed)

## Context
PSYCHOBOS targets Vercel's free tier for hosting both a Vite React SPA (`apps/web`) and a FastAPI Python backend (`apps/api`).

## Decision
Use a **two-project Vercel deployment strategy** from the same Git repository rather than cramming both into a single serverless bundle:

1. **Frontend Project (`psychobos-web`)**
   - Root Directory: `apps/web` (or repo root using root `vercel.json`)
   - Config: `apps/web/vercel.json` (SPA fallback rewrite to `/index.html`)
   - Environment variables:
     - `VITE_API_BASE_URL=https://<your-api-project>.vercel.app`

2. **Backend Project (`psychobos-api`)**
   - Root Directory: `apps/api`
   - Entrypoint: `apps/api/api/index.py` (imports `app` from `psychobos.main`)
   - Config: `apps/api/vercel.json` (`@vercel/python`)
   - Dependencies: `apps/api/requirements.txt` (exported from root `uv.lock` via `uv export`)
   - Environment variables:
     - `QDRANT_MODE=server` (**required** — local disk does not persist on serverless)
     - `QDRANT_URL=<qdrant-cloud-free-cluster-url>`
     - `QDRANT_API_KEY=<qdrant-cloud-api-key>`
     - `QDRANT_COLLECTION=psychobos_docs`
     - `GOOGLE_API_KEY=<gemini-api-key>`
     - `GEMINI_CHAT_MODEL=<active-gemini-flash-model-id>`
     - `GEMINI_EMBEDDING_MODEL=gemini-embedding-001`
     - `GEMINI_EMBEDDING_DIM=768`
     - `CORS_ORIGINS=["https://<your-web-project>.vercel.app"]`
     - `MAX_UPLOAD_MB=4` (Vercel serverless request body limit is ~4.5 MB)

## Known Serverless Constraints
- **Ephemeral filesystem:** `QDRANT_MODE=local` will NOT persist data across invocations. Always use `QDRANT_MODE=server` (e.g., Qdrant Cloud free tier).
- **Request payload size:** Vercel serverless functions reject request bodies above ~4.5 MB (well below local default `MAX_UPLOAD_MB=25`).
- **Execution timeout:** Synchronous PDF parsing + batch embedding can time out on free-tier limits for large PDFs. Future milestone: direct-to-object-storage uploads (e.g., Cloudflare R2) + async ingestion queue.
- **SSE streaming:** Verify streaming behavior on the chosen Vercel runtime/Fluid Compute plan, as buffering or idle timeouts can cut long streams short.
- **Bundle size:** Verify total installed size of `langchain-*`, `qdrant-client`, `grpcio`, and `google-genai` against Vercel Python's serverless bundle limit before first production deploy.
