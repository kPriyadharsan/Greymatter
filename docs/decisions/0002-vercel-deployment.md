# ADR 0002: Vercel Free-Tier Deployment Strategy

## Status
Accepted (configuration prepared; not yet deployed; updated for Zilliz-only storage per ADR 0004)

## Context
PSYCHOBOS targets Vercel's free tier for hosting both a Vite React SPA (`apps/web`) and a FastAPI Python backend (`apps/api`).

## Decision
Use a **two-project Vercel deployment strategy** from the same Git repository:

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
     - `ZILLIZ_CLOUD_URI=<zilliz-public-endpoint-url>`
     - `ZILLIZ_CLOUD_TOKEN=<zilliz-api-key>`
     - `MILVUS_COLLECTION_NAME=psychobos_documents`
     - `GOOGLE_API_KEY=<gemini-api-key>`
     - `GEMINI_CHAT_MODEL=<active-gemini-flash-model-id>`
     - `GEMINI_EMBEDDING_MODEL=gemini-embedding-001`
     - `GEMINI_EMBEDDING_DIM=768`
     - `CORS_ORIGINS=["https://<your-web-project>.vercel.app"]`
     - `MAX_UPLOAD_MB=4` (Vercel serverless request body limit is ~4.5 MB)

## Known Serverless Constraints
- **Request payload size:** Vercel serverless functions reject request bodies above ~4.5 MB (below local default `MAX_UPLOAD_MB=25`).
- **Execution timeout:** Synchronous PDF parsing + batch embedding can time out on free-tier limits for large PDFs. Future milestone: direct-to-object-storage uploads (e.g., Cloudflare R2) + async ingestion queue.
- **SSE streaming:** Verify streaming behavior on the chosen Vercel runtime/Fluid Compute plan.
- **Bundle size:** `pymilvus` pulls in `pandas`, `numpy`, and `grpcio`. Verify total Linux unzipped bundle size against Vercel Python's serverless limit before first production deploy.

## Historical Note
An earlier revision of this ADR referenced Qdrant Cloud / `QDRANT_MODE=server`. That configuration is **superseded** by [ADR 0004](0004-zilliz-only-storage.md).
