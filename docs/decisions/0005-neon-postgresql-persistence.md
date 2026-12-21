# ADR 0005: Neon PostgreSQL for Relational Persistence

> *Historical ADR — `PSYCHOBOS` refers to the application's former name (now `Grey Matter`).*

## Status
Accepted

## Context
PSYCHOBOS previously stored all document metadata exclusively inside Zilliz Cloud (requiring full chunk scans for listing) and kept chat conversations only in browser memory. Adding Neon PostgreSQL provides durable relational storage without replacing Zilliz Cloud for vector search.

## Decision
- Use **Neon PostgreSQL** via **SQLAlchemy 2.x (async)** + **Psycopg 3 (`psycopg[binary]`)** + **Alembic** migrations.
- **Role separation:**
  - PostgreSQL (`documents`, `document_versions`, `conversations`, `messages`) is the source of truth for document metadata, version status, and persistent conversations.
  - Zilliz Cloud (Milvus) remains the source of truth for embeddings and chunk vectors.
- **Dual URLs:**
  - `DATABASE_URL` (pooled PgBouncer endpoint) for FastAPI runtime (`pool_size=2`, `max_overflow=3`, `prepare_threshold=None`).
  - `DATABASE_URL_DIRECT` (direct endpoint) for Alembic migrations (`NullPool`).
- Keep raw file binary storage out of PostgreSQL (deferred to Cloudflare R2 in a future milestone).

## Explicit Limitations
- **Not atomic across systems:** PostgreSQL and Zilliz Cloud do not share a distributed transaction. Ingestion records `pending/processing` before vector upsert and `indexed`/`failed` after. Deletion marks `deleting` before deleting vectors and only removes relational rows once vector deletion succeeds.
- **Single-tenant only:** No authentication or `user_id` ownership columns exist yet. Do not expose PSYCHOBOS as a multi-user service until auth + tenant scoping (ADR 0003) are implemented.
- **No R2 or background queue yet:** Original binary files are not archived and ingestion still runs synchronously in the upload request.
