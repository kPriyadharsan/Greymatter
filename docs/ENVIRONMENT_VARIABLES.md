# Grey Matter — Environment Variables Reference

Grey Matter separates **frontend (public)** and **backend (private/server-side)** configuration into independent environment files:

- `frontend/.env` (template: `frontend/.env.example`)
- `backend/.env` (template: `backend/.env.example`)

Actual `.env` files are ignored by the root `.gitignore`; only `.env.example` templates are committed.

---

## Integration Implementation Status

| Integration | Status | Notes |
|---|---|---|
| Agent orchestration | **Implemented** | 6 deterministic async workflows + declarative sandbox policy simulator + health/catalog API. No external API keys or DB required. |
| Gemini | **Not implemented** | Reserved config only; requires `google-genai` (or HTTP client), chat/embedding service, and quota enforcement. |
| Zilliz / Milvus | **Not implemented** | Reserved config only; requires Milvus/Zilliz SDK, collection schema management, and vector search service. |
| Neon PostgreSQL | **Not implemented** | Reserved config only; requires DB driver (e.g., `psycopg`/`asyncpg` + SQLAlchemy), schema models, and migrations. |
| Google OAuth | **Not implemented** | Reserved config only; requires `/api/v1/auth/*` routes, session storage, CSRF protection, and frontend auth UI. |
| RAG and embeddings | **Not implemented** | Reserved config only; depends on Gemini embeddings, chunking pipeline, Zilliz vector store, and PostgreSQL metadata. |
| Cloudflare R2 | **Not implemented** | Optional/reserved config only; requires S3-compatible client (e.g., `boto3`), upload endpoints, and presigned URL signing. |

---

## Frontend Variables (`frontend/.env`)

All `VITE_*` variables are embedded publicly into the built JavaScript bundle. **Never** place API keys, database URLs, OAuth secrets, Zilliz tokens, or R2 credentials in `frontend/.env`.

| Variable | Status | Scope | Local Default | Production Note |
|---|---|---|---|---|
| `VITE_API_BASE_URL` | Active (`src/services/api.ts`) | Frontend-public | `http://localhost:8000` | Deployed backend HTTPS origin (no trailing slash). |
| `VITE_APP_NAME` | Optional | Frontend-public | `Grey Matter` | Public application display name. |
| `VITE_APP_DESCRIPTION` | Optional | Frontend-public | `AI Agent Orchestration Playground` | Public short description. |
| `VITE_APP_ENV` | Optional | Frontend-public | `development` | Set to `production` on Vercel. |

> `VITE_GOOGLE_OAUTH_CLIENT_ID` is **not** added yet because no frontend authentication flow exists. Add it only when implementing client-side OAuth.

---

## Backend Variables (`backend/.env`)

Loaded via Pydantic Settings in `backend/app/core/config.py`. All optional credentials default to `None` when unset or blank and are masked using `SecretStr` (`repr=False`) so they never appear in logs or exception output.

### A. Application Configuration (Active)

| Variable | Status | Scope | Local Default | Purpose |
|---|---|---|---|---|
| `APP_NAME` | Active | Backend-private | `Grey Matter API` | Reported by `/` and `/api/v1/health`. |
| `APP_ENV` | Active | Backend-private | `development` | Enables strict production CORS checks when `production`. |
| `LOG_LEVEL` | Active | Backend-private | `INFO` | Logging level setting. |

### B. Google Gemini Configuration (Reserved)

| Variable | Status | Scope | Local Default | Purpose |
|---|---|---|---|---|
| `GOOGLE_API_KEY` | Reserved (secret) | Backend-private | *(blank)* | Gemini API key (never expose to frontend). |
| `GEMINI_CHAT_MODEL` | Reserved | Backend-private | `gemini-3.5-flash-lite` | Default chat model identifier. |
| `GEMINI_EMBEDDING_MODEL` | Reserved | Backend-private | `gemini-embedding-001` | Default embedding model identifier. |
| `GEMINI_EMBEDDING_DIM` | Reserved | Backend-private | `768` | Embedding vector dimensionality. |

### C. Zilliz Cloud / Milvus Configuration (Reserved)

| Variable | Status | Scope | Local Default | Purpose |
|---|---|---|---|---|
| `ZILLIZ_CLOUD_URI` | Reserved | Backend-private | *(blank)* | Zilliz Cloud cluster HTTPS endpoint. |
| `ZILLIZ_CLOUD_TOKEN` | Reserved (secret) | Backend-private | *(blank)* | Zilliz Cloud authentication token. |
| `MILVUS_COLLECTION_NAME` | Reserved | Backend-private | `grey_matter_documents` | Target vector collection name. |

### D. RAG and Chunking Configuration (Reserved)

| Variable | Status | Scope | Local Default | Purpose |
|---|---|---|---|---|
| `CHUNK_SIZE` | Reserved | Backend-private | `1000` | Target document chunk length (characters). |
| `CHUNK_OVERLAP` | Reserved | Backend-private | `200` | Overlap between consecutive chunks. |
| `DEFAULT_TOP_K` | Reserved | Backend-private | `5` | Default similarity search result count. |
| `DEFAULT_SCORE_THRESHOLD` | Optional / Reserved | Backend-private | *(unset)* | Optional similarity cutoff (`0.0`–`1.0`); leave unset/commented if unused. |

### E. API and Upload Configuration

| Variable | Status | Scope | Local Default | Purpose |
|---|---|---|---|---|
| `MAX_UPLOAD_MB` | Reserved | Backend-private | `25` | Future file upload limit (MB). |
| `MAX_INPUT_LENGTH` | Active | Backend-private | `2000` | Request text input cap (`100`–`10000`). |
| `MAX_RETRY_ATTEMPTS` | Active | Backend-private | `3` | Retry workflow hard ceiling (`1`–`5`). |
| `STEP_TIMEOUT_SECONDS` | Active | Backend-private | `5.0` | Per-step async timeout (`0.5`–`15.0`). |
| `CORS_ORIGINS` | Active | Backend-private | `http://localhost:5173,http://127.0.0.1:5173` | Allowed frontend origins. Comma-separated format is preferred; JSON string arrays are also supported. Wildcard `*` is stripped when `APP_ENV=production`. |

### F. Neon PostgreSQL Configuration (Reserved)

| Variable | Status | Scope | Local Default | Purpose |
|---|---|---|---|---|
| `DATABASE_URL` | Reserved (secret) | Backend-private | *(blank)* | Runtime pooled connection string (`postgresql://USER:PASSWORD@HOST-pooler.neon.tech/DBNAME?sslmode=require`). |
| `DATABASE_URL_DIRECT` | Reserved (secret) | Backend-private | *(blank)* | Direct non-pooled connection string for schema migrations (`postgresql://USER:PASSWORD@HOST.neon.tech/DBNAME?sslmode=require`). |

Preserve TLS/SSL (`sslmode=require`) and match the connection scheme expected by whichever driver is added later. Never expose database credentials to the frontend.

### G. Google OAuth & Session Configuration (Reserved)

| Variable | Status | Scope | Local Default | Purpose |
|---|---|---|---|---|
| `GOOGLE_OAUTH_CLIENT_ID` | Reserved | Backend-private | *(blank)* | OAuth 2.0 Web Client ID. |
| `GOOGLE_OAUTH_CLIENT_SECRET` | Reserved (secret) | Backend-private | *(blank)* | OAuth 2.0 Client Secret (never expose to frontend). |
| `GOOGLE_OAUTH_REDIRECT_URI` | Reserved | Backend-private | `http://localhost:8000/api/v1/auth/google/callback` | Targets FastAPI directly because `frontend/vite.config.ts` has no dev proxy. Production must use the registered HTTPS callback URL. |
| `SESSION_COOKIE_NAME` | Reserved | Backend-private | `grey_matter_session` | HttpOnly session cookie name. |
| `SESSION_TTL_DAYS` | Reserved | Backend-private | `7` | Session lifetime in days. |
| `SESSION_COOKIE_SECURE` | Reserved | Backend-private | `false` | **Must be `true` in production (HTTPS).** |
| `SESSION_COOKIE_SAMESITE` | Reserved | Backend-private | `lax` | Cookie SameSite policy (`lax`, `strict`, or `none`). |
| `CSRF_COOKIE_NAME` | Reserved | Backend-private | `grey_matter_csrf` | CSRF double-submit cookie name. |
| `AUTH_FRONTEND_URL` | Reserved | Backend-private | `http://localhost:5173` | Post-auth redirect origin (must be HTTPS in production). |

### H. Gemini Embedding Batching & Rate Limiting (Reserved)

| Variable | Status | Scope | Local Default | Purpose |
|---|---|---|---|---|
| `GEMINI_EMBEDDING_BATCH_SIZE` | Reserved | Backend-private | `100` | Texts per embedding API request. |
| `GEMINI_EMBEDDING_MAX_CONCURRENCY` | Reserved | Backend-private | `1` | Max concurrent embedding requests. |
| `GEMINI_EMBEDDING_MAX_RETRIES` | Reserved | Backend-private | `3` | Retry count for transient errors. |
| `GEMINI_EMBEDDING_REQUESTS_PER_MINUTE` | Reserved | Backend-private | `60` | RPM throttle limit. |
| `GEMINI_EMBEDDING_MAX_RETRY_SECONDS` | Reserved | Backend-private | `60` | Max backoff/retry budget (seconds). |

### I. Gemini Quota Management (Reserved)

| Variable | Status | Scope | Local Default | Purpose |
|---|---|---|---|---|
| `GEMINI_EMBEDDING_TOKENS_PER_MINUTE` | Reserved | Backend-private | `20000` | Embedding TPM budget. |
| `GEMINI_EMBEDDING_REQUESTS_PER_DAY` | Reserved | Backend-private | `900` | Embedding RPD budget. |
| `GEMINI_CHAT_REQUESTS_PER_MINUTE` | Reserved | Backend-private | `3` | Chat RPM budget. |
| `GEMINI_CHAT_TOKENS_PER_MINUTE` | Reserved | Backend-private | `200000` | Chat TPM budget. |
| `GEMINI_CHAT_REQUESTS_PER_DAY` | Reserved | Backend-private | `15` | Chat RPD budget. |
| `GEMINI_CHAT_MAX_OUTPUT_TOKENS` | Reserved | Backend-private | `1024` | Max output tokens per chat call. |
| `GEMINI_QUOTA_LOCAL_FALLBACK` | Reserved | Backend-private | `true` | In-process fallback when no shared quota store exists. **Not distributed production quota coordination.** |

### J. Cloudflare R2 Configuration (Optional / Reserved)

| Variable | Status | Scope | Local Default | Purpose |
|---|---|---|---|---|
| `R2_ACCOUNT_ID` | Optional / Reserved | Backend-private | *(blank)* | Cloudflare account ID. |
| `R2_BUCKET_NAME` | Optional / Reserved | Backend-private | `grey-matter-files` | Target R2 bucket name. |
| `R2_ACCESS_KEY_ID` | Optional / Reserved (secret) | Backend-private | *(blank)* | R2 S3 access key ID. |
| `R2_SECRET_ACCESS_KEY` | Optional / Reserved (secret) | Backend-private | *(blank)* | R2 S3 secret access key. |
| `R2_S3_ENDPOINT_URL` | Optional / Reserved | Backend-private | *(blank)* | `https://<account-id>.r2.cloudflarestorage.com`. |
| `R2_REGION` | Optional / Reserved | Backend-private | `auto` | R2 region identifier. |
| `R2_PRESIGNED_UPLOAD_TTL_SECONDS` | Optional / Reserved | Backend-private | `600` | Presigned PUT URL expiry (seconds). |
| `R2_PRESIGNED_DOWNLOAD_TTL_SECONDS` | Optional / Reserved | Backend-private | `300` | Presigned GET URL expiry (seconds). |
| `R2_MULTIPART_THRESHOLD_MB` | Optional / Reserved | Backend-private | `100` | Multipart upload threshold (MB). |
| `R2_UPLOAD_PART_SIZE_MB` | Optional / Reserved | Backend-private | `16` | Multipart chunk size (MB). |

---

## Vercel Production Deployment Configuration

Configure two **independent** Vercel projects from the same repository.

### Frontend Project (`Root Directory: frontend`)

```text
VITE_API_BASE_URL=https://<your-backend-project>.vercel.app
VITE_APP_NAME=Grey Matter
VITE_APP_DESCRIPTION=AI Agent Orchestration Playground
VITE_APP_ENV=production
```

Never add backend credentials or secrets to the frontend Vercel project.

### Backend Project (`Root Directory: backend`)

```text
APP_ENV=production
LOG_LEVEL=INFO
CORS_ORIGINS=https://<your-frontend-project>.vercel.app
```

When Google OAuth is eventually implemented, also set `SESSION_COOKIE_SECURE=true`, `GOOGLE_OAUTH_REDIRECT_URI=https://<your-backend-or-proxy-origin>/api/v1/auth/google/callback`, `AUTH_FRONTEND_URL=https://<your-frontend-project>.vercel.app`, and the OAuth credentials. Add Gemini, Zilliz, Neon, or R2 credentials only once those integrations are actually implemented.
