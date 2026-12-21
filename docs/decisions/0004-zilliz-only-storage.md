# ADR 0004: Consolidate on Zilliz Cloud (Milvus) Only

> *Historical ADR — `PSYCHOBOS` refers to the application's former name (now `Grey Matter`).*

## Status
Accepted (supersedes earlier Qdrant-based configuration)

## Context
During Prompt 04, PSYCHOBOS added `MilvusStore` (targeting Zilliz Cloud Free) alongside the legacy `QdrantStore` behind a `VectorStoreProtocol` and `VECTOR_STORE_PROVIDER` switch. Maintaining two vector databases added dead dependencies (`qdrant-client`, `langchain-qdrant`), duplicate health schemas, extra configuration knobs, and confusing frontend labels.

## Decision
Standardize PSYCHOBOS on **Zilliz Cloud (Milvus via `pymilvus`)** as the sole vector database:

- Remove `QdrantStore`, `store_protocol.py`, `docker-compose.yml` (Qdrant container), `qdrant-client`, `langchain-qdrant`, and all `QDRANT_*` / `VECTOR_STORE_PROVIDER` / unused `ZILLIZ_CLUSTER_NAME` variables.
- Simplify `RAGService` to depend directly on `MilvusStore` (still accepting an injected `milvus_client` for fast offline tests using `FakeMilvusClient`).
- Replace the legacy `qdrant` object on `GET /health` with `vector_db` (`provider: "Zilliz Cloud"`, `collection`, `ready`, `vector_dim`, `points_count`, `detail`).
- Keep zero silent fallbacks to in-memory or local storage in production code.

## Consequences
- Smaller, clearer configuration and codebase.
- No local Docker requirement for vector storage.
- Offline unit/API tests remain fast and cloud-free via `FakeMilvusClient`.
- Note: `pymilvus` pulls in `pandas`, so Vercel Python bundle size must be verified before first production deploy.
