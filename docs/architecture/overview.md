# Architecture Overview

```text
React + Vite (apps/web)
        │  HTTP / SSE (centralized typed client)
        ▼
FastAPI (apps/api/src/psychobos/api)
        ├──► PostgreSQL (Neon, SQLAlchemy 2.x + Psycopg 3)
        │      documents, document_versions, conversations, messages
        └──► RAG Package (apps/api/src/psychobos/rag)
               │  LangChain orchestration (Gemini, chunking, prompts, citations)
               ▼
             Zilliz Cloud (Milvus via pymilvus)  +  Google Gemini
```

## Key Boundaries

- **`apps/web`** never receives Gemini, Zilliz Cloud, or PostgreSQL credentials.
- **`apps/api/src/psychobos/db`** encapsulates ORM models, Neon async engine lifecycle (`DatabaseManager`), safe redacted error classification, and repositories.
- **`apps/api/src/psychobos/rag`** owns loading, chunking, citation validation, prompt-injection hardening, `MilvusStore` (Zilliz Cloud), and Gemini factories.
- **`apps/api/migrations`** holds Alembic migrations targeting `DATABASE_URL_DIRECT` only.
- **`apps/api/src/psychobos/cli`** preserves existing CLI commands plus `psychobos db backfill`.

## `DEFAULT_SCORE_THRESHOLD` Behavior

- When `DEFAULT_SCORE_THRESHOLD=` is empty in `.env`, `Settings` normalizes it to `None`.
- When `None`, `MilvusStore` applies **no** additional similarity-score cutoff; result count is bounded by `DEFAULT_TOP_K` (default `5`).
- Milvus `COSINE` returns higher scores for more similar vectors, so an explicit threshold filters out hits where `score < score_threshold`.

## Known Limitations

1. **No authentication / multi-tenant isolation:** Single-tenant only (see [ADR 0003](../decisions/0003-document-identity-multitenancy.md)).
2. **No cross-system atomicity:** PostgreSQL and Zilliz Cloud are updated sequentially with explicit state tracking (`pending`/`processing`/`indexed`/`failed`/`deleting`).
3. **No raw file object storage / async worker yet:** Original PDF/TXT/MD binaries are not stored in PostgreSQL or R2 yet; ingestion runs synchronously.
4. **Prompt-injection & citation caveats:** Delimiter hardening reduces injection risk without eliminating it. Citation validation verifies index mapping, not semantic entailment.
