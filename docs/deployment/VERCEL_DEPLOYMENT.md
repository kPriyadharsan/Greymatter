# Grey Matter — Vercel Production Deployment Guide (Option 1: Same-Origin Rewrites)

This guide covers deploying **Grey Matter** as **two independent Vercel projects** connected to the same GitHub repository (`kPriyadharsan/Greymatter`) on branch `recovery/grey-matter-original`, using **Option 1: same-origin external rewrites** on free `*.vercel.app` domains.

> **Do not commit secrets or fake backend hostnames.** Only substitute `<backend-project>.vercel.app` and `<frontend-project>.vercel.app` after Vercel assigns the real project domains.

---

## 1. Architecture Diagram

```text
Browser
  │
  ▼  https://<frontend-project>.vercel.app  (first-party origin)
┌──────────────────────────────────────────────────────────┐
│  Project A — Grey Matter Frontend (Root: frontend)       │
│  • ^/api/(.*)$  ──route──▶  ${BACKEND_URL}/api/$1        │
│  • ^/health$    ──route──▶  ${BACKEND_URL}/health        │
│  • filesystem   ──static─▶  dist/*                       │
│  • /(.*)        ──SPA────▶  /index.html                  │
└──────────────────────────────────────────────────────────┘
  │
  ▼  https://<backend-project>.vercel.app   (FastAPI / Python 3.12)
┌──────────────────────────────────────────────────────────┐
│  Project B — Grey Matter Backend (Root: backend)         │
│  • Entrypoint: greymatter.main:app ([tool.vercel])       │
│  • Neon PostgreSQL (pooled DATABASE_URL, rev 0004)       │
│  • Zilliz Cloud (psychobos_documents, 445 vectors, 768d) │
│  • Google Gemini (chat + embeddings)                     │
│  • Google OIDC (Authorization Code + PKCE S256)          │
└──────────────────────────────────────────────────────────┘
```

Because browsers only ever talk to `https://<frontend-project>.vercel.app`:
- Session (`greymatter_session`) and CSRF (`greymatter_csrf`) cookies remain **first-party** (`SameSite=Lax`, `Secure`).
- `VITE_API_BASE_URL` stays **empty** so all API calls use relative `/api/...` paths.
- Safari, Firefox, and strict privacy browsers work without third-party cookie failures.

---

## 2. Backend Vercel Project Configuration (Project B)

| Setting | Value |
|---|---|
| Repository | `kPriyadharsan/Greymatter` |
| Production Branch | `recovery/grey-matter-original` |
| Root Directory | `backend` |
| Framework Preset | `FastAPI` |
| Python Version | `3.12` (pinned in `backend/.python-version`) |
| Entrypoint | `greymatter.main:app` (`[tool.vercel]` in `backend/pyproject.toml`; `backend/api/index.py` kept as compatibility wrapper) |
| Dependencies | `backend/pyproject.toml` + `backend/uv.lock` (do **not** depend on root `.venv`) |
| Config File | `backend/vercel.json` (zero-config, no legacy `builds`/`routes`) |

---

## 3. Frontend Vercel Project Configuration (Project A)

| Setting | Value |
|---|---|
| Repository | `kPriyadharsan/Greymatter` |
| Production Branch | `recovery/grey-matter-original` |
| Root Directory | `frontend` |
| Framework Preset | `Vite` |
| Include source files outside of Root Directory | **Enabled** (grants access to root `package.json`, `package-lock.json`, `packages/shared/`) |
| Install Command | Leave default if Vercel detects the npm workspace root; otherwise verify `cd .. && npm ci` in the first build log |
| Build Command | `npm run build` |
| Output Directory | `dist` |
| Config File | `frontend/vercel.json` |

> **Workspace note:** Root `package.json` defines `"workspaces": ["frontend", "packages/*"]` and root `package-lock.json` locks dependencies. Verify during the first Vercel frontend build that `npm ci` runs against the root lockfile cleanly.

---

## 4. Production Branch Selection

Set **Production Branch** to `recovery/grey-matter-original` on **both** Vercel projects (unless and until you explicitly merge `recovery/grey-matter-original` into `main`).

---

## 5. Root Directory Settings

- Project A: `frontend`
- Project B: `backend`

The root `vercel.json` only applies when Root Directory is empty; explicit Root Directories isolate each project cleanly.

---

## 6. Frontend Workspace Install & Build Behavior

1. Vercel resolves dependencies using root `package.json` + `package-lock.json` when **Include source files outside of Root Directory** is enabled.
2. `npm run build` inside `frontend/` runs `tsc -b && vite build`, writing static output to `frontend/dist`.
3. `vite.config.ts` dev proxy applies **only** to `vite dev`; production builds emit relative `/api/...` and `/health` requests when `VITE_API_BASE_URL` is empty.

---

## 7. Environment-Driven Proxy Routing (`frontend/vercel.json`)

`frontend/vercel.json` uses Vercel's `routes` array with request-time environment-variable interpolation (`"env": ["BACKEND_URL"]`). **No backend hostname is hardcoded** in source code or routing config.

```json
{
  "$schema": "https://openapi.vercel.sh/vercel.json",
  "buildCommand": "npm run build",
  "outputDirectory": "dist",
  "routes": [
    {
      "src": "^/api/(.*)$",
      "dest": "${BACKEND_URL}/api/$1",
      "env": ["BACKEND_URL"]
    },
    {
      "src": "^/health$",
      "dest": "${BACKEND_URL}/health",
      "env": ["BACKEND_URL"]
    },
    {
      "handle": "filesystem"
    },
    {
      "src": "/(.*)",
      "dest": "/index.html"
    }
  ]
}
```

Precedence order:
1. `^/api/(.*)$` → `${BACKEND_URL}/api/$1` (forwards all API methods, bodies, headers, cookies, query strings, and SSE streams).
2. `^/health$` → `${BACKEND_URL}/health`.
3. `{ "handle": "filesystem" }` serves built static assets (`dist/assets/*`, favicons, icons, manifest).
4. `/(.*)` → `/index.html` handles React Router SPA deep links.

> **Important:** Set `BACKEND_URL` **without a trailing slash** (for example `https://your-backend-project.vercel.app`) in Project A's Vercel Environment Variables (at least for Production). Do **not** prefix it with `VITE_`.

This single routing configuration covers:
- `/api/v1/auth/google/start` & `/api/v1/auth/google/callback`
- `/api/v1/auth/me` & `/api/v1/auth/logout`
- `/api/v1/documents`, `/api/v1/documents/{doc_id}`, `/api/v1/documents/{doc_id}/versions`
- `/api/v1/conversations`, `/api/v1/conversations/{conversation_id}`
- `/api/v1/storage/summary`
- `/api/v1/query` & `/api/v1/query/stream` (SSE)
- `/health`

---

## 8. Backend-First Deployment & Domain-Discovery Sequence

1. **Create & deploy Project B (Backend)** first with all required env vars (temporarily using placeholder values for `AUTH_FRONTEND_URL` / `CORS_ORIGINS` if Project A's domain is unknown yet). Record `https://<backend-project>.vercel.app`.
2. **Create & deploy Project A (Frontend)** with `BACKEND_URL=https://<backend-project>.vercel.app` (no trailing slash), `VITE_API_BASE_URL` empty/unset, and `VITE_MAX_UPLOAD_MB=4`. Record `https://<frontend-project>.vercel.app`.
3. **Update Project B's env vars** (`AUTH_FRONTEND_URL`, `GOOGLE_OAUTH_REDIRECT_URI`, `CORS_ORIGINS`) with `https://<frontend-project>.vercel.app` and **redeploy Project B**.
4. **Register Google Cloud Console** Authorized JavaScript origin and redirect URI (Sections 10–11).
5. *(No code or `frontend/vercel.json` edits are needed when the backend URL changes — update `BACKEND_URL` in Project A and redeploy.)*

---

## 9. Production Environment-Variable Checklists

### Project A — Frontend (`frontend`)

| Variable | Required | Type | Production Value | Default |
|---|---|---|---|---|
| `BACKEND_URL` | **Required (Production)** | Routing config (not `VITE_`) | Actual backend Vercel HTTPS origin without trailing slash | *(none)* |
| `VITE_API_BASE_URL` | Optional | Public | *(leave empty / unset)* | `""` |
| `VITE_MAX_UPLOAD_MB` | Recommended | Public | `4` | `25` |

> Never prefix `BACKEND_URL` with `VITE_`, and never add `GOOGLE_API_KEY`, `ZILLIZ_CLOUD_TOKEN`, `DATABASE_URL`, `GOOGLE_OAUTH_CLIENT_SECRET`, or any other backend secret to Project A.

### Project B — Backend (`backend`)

| Variable | Required | Type | Production Value / Format | Default |
|---|---|---|---|---|
| `DATABASE_URL` | **Required** | Secret | `postgresql://<user>:<pass>@<host>-pooler.<region>.neon.tech/<db>?sslmode=require` | `None` |
| `DATABASE_URL_DIRECT` | Optional (migrations only) | Secret | `postgresql://<user>:<pass>@<host>.<region>.neon.tech/<db>?sslmode=require` | `None` |
| `ZILLIZ_CLOUD_URI` | **Required** | Secret | `https://<cluster-endpoint>.zillizcloud.com` | `None` |
| `ZILLIZ_CLOUD_TOKEN` | **Required** | Secret | Zilliz Cloud API key | `None` |
| `MILVUS_COLLECTION_NAME` | **Required** | Config | `psychobos_documents` *(existing 445-vector collection)* | `psychobos_documents` |
| `GOOGLE_API_KEY` | **Required** | Secret | Google Gemini API key | `None` |
| `GEMINI_CHAT_MODEL` | **Required** | Config | Active Gemini chat model ID | `""` |
| `GEMINI_EMBEDDING_MODEL` | Optional | Config | `gemini-embedding-001` *(must match existing vectors)* | `gemini-embedding-001` |
| `GEMINI_EMBEDDING_DIM` | Optional | Config | `768` *(must match existing vectors)* | `768` |
| `GOOGLE_OAUTH_CLIENT_ID` | **Required** | Config | `<id>.apps.googleusercontent.com` | `None` |
| `GOOGLE_OAUTH_CLIENT_SECRET` | **Required** | Secret | Google OAuth client secret | `None` |
| `GOOGLE_OAUTH_REDIRECT_URI` | **Required** | Config | `https://<frontend-project>.vercel.app/api/v1/auth/google/callback` | `None` |
| `AUTH_FRONTEND_URL` | **Required** | Config | `https://<frontend-project>.vercel.app` | `http://localhost:5173` |
| `CORS_ORIGINS` | **Required** | Config | `["https://<frontend-project>.vercel.app"]` | localhost list |
| `SESSION_COOKIE_NAME` | Optional | Config | `greymatter_session` | `greymatter_session` |
| `CSRF_COOKIE_NAME` | Optional | Config | `greymatter_csrf` *(must match `api.ts`)* | `greymatter_csrf` |
| `SESSION_TTL_DAYS` | Optional | Config | `7` | `7` |
| `SESSION_COOKIE_SECURE` | **Required** | Config | `true` *(enforced by Settings validator for non-local HTTPS)* | `false` |
| `SESSION_COOKIE_SAMESITE` | **Required** | Config | `lax` | `lax` |
| `MAX_UPLOAD_MB` | Recommended | Config | `4` *(matches `VITE_MAX_UPLOAD_MB=4`)* | `25` |
| `CHUNK_SIZE` | Optional | Config | `1000` | `1000` |
| `CHUNK_OVERLAP` | Optional | Config | `200` | `200` |
| `DEFAULT_TOP_K` | Optional | Config | `5` | `5` |
| `DEFAULT_SCORE_THRESHOLD` | Optional | Config | *(unset / empty)* | `None` |
| `GEMINI_EMBEDDING_BATCH_SIZE` | Optional | Config | `100` | `100` |
| `GEMINI_EMBEDDING_MAX_CONCURRENCY` | Optional | Config | `1` | `1` |
| `GEMINI_EMBEDDING_MAX_RETRIES` | Optional | Config | `3` | `3` |
| `GEMINI_EMBEDDING_REQUESTS_PER_MINUTE` | Optional | Config | `60` | `60` |
| `GEMINI_EMBEDDING_TOKENS_PER_MINUTE` | Optional | Config | `20000` | `20000` |
| `GEMINI_EMBEDDING_REQUESTS_PER_DAY` | Optional | Config | `900` | `900` |
| `GEMINI_EMBEDDING_MAX_RETRY_SECONDS` | Optional | Config | `60` | `60` |
| `GEMINI_CHAT_REQUESTS_PER_MINUTE` | Optional | Config | `3` | `3` |
| `GEMINI_CHAT_TOKENS_PER_MINUTE` | Optional | Config | `200000` | `200000` |
| `GEMINI_CHAT_REQUESTS_PER_DAY` | Optional | Config | `15` | `15` |
| `GEMINI_CHAT_MAX_OUTPUT_TOKENS` | Optional | Config | `1024` | `1024` |
| `GEMINI_QUOTA_LOCAL_FALLBACK` | Recommended | Config | `false` *(local fallback is not distributed across serverless instances)* | `true` |

---

## 10. Google Cloud Console — Authorized JavaScript Origins

Add:
- `https://<frontend-project>.vercel.app`

(Keep `http://localhost:5173` if you still develop locally.)

---

## 11. Google Cloud Console — Authorized Redirect URIs

Add:
- `https://<frontend-project>.vercel.app/api/v1/auth/google/callback`

(Must match `GOOGLE_OAUTH_REDIRECT_URI` character-for-character.)

---

## 12. Session & CSRF Cookie Architecture

- `greymatter_session`: `HttpOnly=true`, `Secure=true`, `SameSite=Lax`, `Path=/`, opaque hashed token stored in Neon `user_sessions`.
- `greymatter_csrf`: `HttpOnly=false`, `Secure=true`, `SameSite=Lax`, `Path=/`, mirrored in `X-CSRF-Token` header on mutations.
- `clear_auth_cookies` sends matching `HttpOnly`, `Secure`, and `SameSite` flags on logout so browsers reliably delete cookies.
- `Settings` enforces:
  - `SESSION_COOKIE_SAMESITE=none` requires `SESSION_COOKIE_SECURE=true`.
  - Any non-local `https://` `AUTH_FRONTEND_URL` requires `SESSION_COOKIE_SECURE=true`.
- Credentialed CORS automatically disables `allow_credentials` if `"*"` is ever present in `CORS_ORIGINS`.

---

## 13. PDF Upload Size Restrictions

- **Vercel serverless limit:** ~4.5 MB request body (4,500,000 bytes decimal / 4.5 MiB).
- **Configured initial production limit:** `MAX_UPLOAD_MB=4` (backend) and `VITE_MAX_UPLOAD_MB=4` (frontend) = `4,194,304` bytes, leaving ~`305 KB` headroom for multipart form boundaries and metadata fields.
- Oversized files are rejected **before** upload on the frontend and return HTTP `413` on the backend (`max_bytes + 1` read guard; never silently truncated).
- Local development continues to default to `25 MB` unless overridden.

---

## 14. SSE Verification Procedure

After deploying, verify incremental token streaming through the frontend rewrite:

1. Sign in via `https://<frontend-project>.vercel.app`.
2. Open DevTools → **Network** → filter by `stream`.
3. Ask a question in **AI Assistant**.
4. Confirm response headers include:
   - `content-type: text/event-stream`
   - `cache-control: no-cache, no-transform`
   - `x-accel-buffering: no`
5. Confirm `event: sources`, incremental `event: token`, and terminal `event: done` arrive progressively (not all at once after completion).
6. If Vercel's rewrite proxy buffers SSE, evaluate switching to same-site custom subdomains (`app.<domain>` / `api.<domain>`) so the browser connects directly to Project B.

---

## 15. Database & Vector Collection Preservation

- **Neon PostgreSQL:** Existing revision `0004_library_versioning (head)`. Never drop/reset tables or run unapproved migrations. Use pooled `DATABASE_URL` (`-pooler`) for runtime.
- **Zilliz Cloud:** Keep `MILVUS_COLLECTION_NAME=psychobos_documents` (`445` vectors, dimension `768`). Do **not** point production at `greymatter_documents` (`0` vectors).

---

## 16. First Deployment Smoke-Test Sequence

1. `GET https://<backend-project>.vercel.app/health` → HTTP `200`, `status: "ok"`.
2. `GET https://<frontend-project>.vercel.app/health` → HTTP `200` (proves rewrite works).
3. `GET https://<frontend-project>.vercel.app/api/v1/auth/me` → HTTP `200`, `authenticated: false`.
4. Deep-link refresh test: load `/knowledge-base`, `/assistant`, `/settings` directly → no `404`.
5. Click **Sign in with Google** → completes OAuth callback on frontend domain → `authenticated: true`.
6. Inspect DevTools cookies: `greymatter_session` (`HttpOnly`, `Secure`, `SameSite=Lax`) and `greymatter_csrf` (`Secure`, `SameSite=Lax`).
7. Verify **My Library** lists existing document(s) and **Storage Summary** loads.
8. Verify uploading a `>4 MB` file is blocked client-side before sending a network request.
9. Run one short query and confirm citations + incremental SSE streaming.
10. Sign out → confirm cookies are cleared and `GET /api/v1/documents` returns `401`.

---

## 17. Rollback Procedure

1. Open the affected Vercel project (**Project A** or **Project B**) → **Deployments**.
2. Select the last known-good deployment → **⋯ → Promote to Production** (instant rollback, no Git revert required).
3. If an env-var change caused the failure, revert the variable in **Settings → Environment Variables** and redeploy.
4. Neon and Zilliz data are unaffected by frontend/backend rollbacks.

---

## 18. Known Limitations

- **Large PDFs (>4 MB) are unsupported** on initial Vercel deployment (no R2 / Blob direct upload implemented).
- **Synchronous PDF ingestion:** Parsing + batched Gemini embeddings + Zilliz upsert execute inside the HTTP request and can hit serverless execution timeouts on large/multi-page PDFs. No background worker queue exists yet.
- **Cold-start / bundle size pending cloud verification:** Local Windows `site-packages` (incl. dev deps) is ~`223.5 MB` (under Vercel's 500 MB standard limit / 5 GB Large Functions beta); verify actual Linux wheel size on first Vercel build.
- **No Vercel CLI locally:** Actual Vercel cloud builds have not yet been executed.
