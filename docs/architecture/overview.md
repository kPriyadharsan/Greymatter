# Architecture Overview

```text
React + Vite (apps/web)
        │  HTTP / SSE (centralized typed client)
        ▼
FastAPI (apps/api/src/psychobos/api)
        │  Domain models & exceptions
        ▼
RAG Package (apps/api/src/psychobos/rag)
        │  LangChain orchestration
        ▼
Qdrant (vector store)  +  Google Gemini (embeddings & chat)
```

## Key Boundaries

- **`apps/web`** never receives Gemini or Qdrant credentials. It talks exclusively to FastAPI via `VITE_API_BASE_URL` (or the Vite dev proxy locally).
- **`apps/api/src/psychobos/api`** handles HTTP transport, validation, CORS, SSE formatting, and exception-to-HTTP mapping. It does not import `langchain_*` or `qdrant_client` directly.
- **`apps/api/src/psychobos/rag`** encapsulates loaders (`.pdf`, `.txt`, `.md`), chunking, deterministic IDs (`uuid5` from SHA-256 content hash), prompt formatting, Qdrant access, and Gemini factories.
- **`apps/api/src/psychobos/cli`** reuses `RAGService` directly for offline ingestion, querying, and document management.
- **`apps/api/src/psychobos/core`** holds typed runtime settings (`pydantic-settings`).

## Known Limitations (Current Milestone)

1. **No authentication / multi-tenant isolation:** `doc_id` is derived globally from `sha256(file_bytes)`. See [ADR 0003](../decisions/0003-document-identity-multitenancy.md) for the required user-scoped identity and mandatory Qdrant filter changes.
2. **No relational database:** Document listing scrolls Qdrant payloads in memory (`O(total_chunks)`). Conversations are stored in browser memory only.
3. **Citation validation limits:** Numeric citations `[n]` are extracted and validated against retrieved source indices (`cited`, `uncited`, `no_sources`, `invalid_citations`). This guarantees cited links point to real retrieved chunks, **not** semantic entailment (i.e., it verifies index validity, not whether the model faithfully summarized the excerpt).
4. **Prompt-injection hardening limits:** `<retrieved_documents>` XML delimiters, tag neutralization, and explicit system rules reduce indirect prompt injection risk, but **no prompt-level defense eliminates prompt injection completely**. Do not grant untrusted RAG chains sensitive tool access or pass secrets into prompt context.
5. **Synchronous ingestion & non-transactional overwrite:** Uploads run in a single HTTP request (risking serverless timeouts on large PDFs). `overwrite=True` upserts before deleting stale chunks to avoid wiping data on early failure, though remote multi-batch failures can still leave mixed versions until versioned pointers are introduced.
