# ADR 0002: Vercel Free-Tier Deployment Strategy

## Status
Accepted (updated for root-level `frontend/` and `backend/` monorepo migration; not yet deployed)

## Context
Grey Matter hosts a Vite React SPA (`frontend/`, package `@greymatter/web`) and a FastAPI Python backend (`backend/`, package `greymatter`) inside one Git repository (`kPriyadharsan/Greymatter`).

## Decision
Use a **two-project Vercel deployment strategy** from the same Git repository:

1. **Frontend Project (`Grey Matter Frontend`)**
   - Root Directory: `frontend`
   - Framework Preset: `Vite`
   - Enable **Include source files outside of the Root Directory** so root `package.json`, `package-lock.json`, and `packages/shared/` are accessible during workspace builds.
   - Install Command: `npm ci` (at workspace root) or default workspace install
   - Build Command: `npm run build`
   - Output Directory: `dist`
   - Config: `frontend/vercel.json` (SPA fallback rewrite to `/index.html`)
   - Environment variables (public only):
     - `VITE_API_BASE_URL=https://<your-backend-domain>`

2. **Backend Project (`Grey Matter Backend`)**
   - Root Directory: `backend`
   - Framework Preset: `FastAPI` (Vercel Python runtime powered by `uv`)
   - Entrypoint: configured via `[tool.vercel] entrypoint = "greymatter.main:app"` in `backend/pyproject.toml` (with `backend/api/index.py` preserved as compatibility wrapper)
   - Python Version: `3.12` (`backend/.python-version`)
   - Dependencies: `backend/pyproject.toml` + `backend/uv.lock` (canonical source of truth; legacy `backend/requirements.txt` retained for reference)
   - Config: `backend/vercel.json` (no obsolete legacy `builds`/`routes` array)
   - Environment variables (server-side only):
     - `ZILLIZ_CLOUD_URI=<zilliz-public-endpoint-url>`
     - `ZILLIZ_CLOUD_TOKEN=<zilliz-api-key>`
     - `MILVUS_COLLECTION_NAME=psychobos_documents`
     - `GOOGLE_API_KEY=<gemini-api-key>`
     - `GEMINI_CHAT_MODEL=<active-gemini-flash-model-id>`
     - `GEMINI_EMBEDDING_MODEL=gemini-embedding-001`
     - `GEMINI_EMBEDDING_DIM=768`
     - `DATABASE_URL=<neon-pooled-url-with-sslmode=require>`
     - `DATABASE_URL_DIRECT=<neon-direct-url-with-sslmode=require>`
     - `GOOGLE_OAUTH_CLIENT_ID=<oauth-client-id>`
     - `GOOGLE_OAUTH_CLIENT_SECRET=<oauth-client-secret>`
     - `GOOGLE_OAUTH_REDIRECT_URI=https://<your-backend-or-proxy-domain>/api/v1/auth/google/callback`
     - `AUTH_FRONTEND_URL=https://<your-frontend-domain>`
     - `SESSION_COOKIE_NAME=greymatter_session`
     - `SESSION_COOKIE_SECURE=true`
     - `SESSION_COOKIE_SAMESITE=lax`
     - `CSRF_COOKIE_NAME=greymatter_csrf`
     - `CORS_ORIGINS=["https://<your-frontend-domain>"]`
     - `MAX_UPLOAD_MB=25` *(local default preserved; note ~4.5 MB serverless body limit below)*

## Known Serverless Constraints
- **Request payload size:** Vercel serverless functions reject request bodies above ~4.5 MB (below default `MAX_UPLOAD_MB=25`).
- **Execution timeout:** Synchronous PDF parsing + batch embedding can time out on free-tier limits for large PDFs. Cloudflare R2 direct uploads + async worker queue are **not** implemented yet (planned future milestone).
- **SSE streaming:** Verify streaming behavior on the chosen Vercel runtime/Fluid Compute plan.
- **Bundle size:** `pymilvus` pulls in `pandas`, `numpy`, and `grpcio`. Verify total Linux unzipped bundle size against Vercel Python's serverless limit before first production deploy.
- **Cross-origin cookies:** If frontend and backend use different Vercel subdomains (`*.vercel.app`), verify `SESSION_COOKIE_SAMESITE` (`none` + `Secure=true` or same-site custom domain / rewrite proxy) before enabling production OAuth.

## Historical Note
An earlier revision referenced Qdrant Cloud / `QDRANT_MODE=server` (superseded by [ADR 0004](0004-zilliz-only-storage.md)) and `apps/web` / `apps/api` paths (migrated to root `frontend/` and `backend/`).
