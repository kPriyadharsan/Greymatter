# ADR 0003: Document Identity & Future Multi-Tenant Isolation

> *Historical ADR — path and project name reflect the pre-migration `PSYCHOBOS` / `apps/api/src/psychobos` layout (now `Grey Matter` / `backend/greymatter`).*

## Status
Proposed (Design documented — not yet implemented)

## Current Behavior (Single-Tenant Only)
`apps/api/src/psychobos/rag/chunker.py` derives `doc_id` globally from the raw file bytes:

```python
doc_id = uuid5(NAMESPACE, f"doc:{sha256(file_bytes)}")
```

Chunk IDs are derived from `doc_id:chunk_index`.

> **WARNING:** The current implementation is **NOT safe for multiple users**.

### Implications of Global Content-Hash IDs
1. **Cross-user collision & data leak:** If User A and User B upload the exact same PDF, both map to the same `doc_id`. Returning `status="skipped"` leaks that another user already uploaded that document.
2. **Unauthorized overwrite/deletion:** One user deleting or overwriting `doc_id` would affect every other user sharing that file.
3. **Tag/filename clobbering:** Identical bytes uploaded under a different filename or tag set either silently skip or overwrite the previous metadata globally.

## Required Changes for Multi-Tenant Support (Future Milestone)
1. **Authentication & principal context:** Inject authenticated `user_id` (and optional `workspace_id`) via FastAPI dependency — never trust a client-supplied `user_id`.
2. **User-scoped document ID:**
   - Replace global `doc_id` with either a random UUIDv4 stored in PostgreSQL (with a composite unique constraint on `(user_id, content_hash)` for per-user deduplication) **or** `uuid5(NAMESPACE, f"doc:{user_id}:{content_hash}")`.
3. **Mandatory vector-store field & filter scoping:**
   - Write `user_id` (and optional `workspace_id`) on every Milvus entity in Zilliz Cloud.
   - Add `user_id` to the collection schema before multi-tenant ingestion begins.
   - Enforce `user_id == current_user.id` unconditionally inside `MilvusStore` for `similarity_search_with_score`, `get_document`, `list_documents`, `delete_document`, and `delete_stale_chunks` — never leave tenant filtering optional at the route layer.
4. **Duplicate & overwrite semantics:**
   - Deduplication becomes strictly per `(user_id, content_hash)` (two users may independently store identical files without seeing each other's metadata).
   - Overwrite / deletion checks ownership against `user_id` before mutating vectors.

## Partial Overwrite Consistency Note
Currently, `overwrite=True` builds all chunks first, calls `add_documents()`, and only afterwards deletes stale trailing chunk IDs (`delete_stale_chunks()`). This prevents wiping a document if chunking or the initial embedding call fails.

However, because Milvus/Zilliz batch upserts are **not multi-row transactional**, a mid-batch network failure against Zilliz Cloud could leave a mix of old and new chunks temporarily (e.g., new metadata on early chunks, old metadata on later chunks).

*(Historical note: an earlier revision of this ADR referenced Qdrant payload filters and `QdrantStore`; superseded by [ADR 0004](0004-zilliz-only-storage.md).)*

**Production mitigation (future milestone):**
- Store an active `version_id` per document in PostgreSQL.
- Ingest new chunks tagged with `metadata.version_id = new_version`.
- Atomically flip `active_version_id` in PostgreSQL once all chunks upsert successfully.
- Delete points for the old `version_id` asynchronously afterward.
