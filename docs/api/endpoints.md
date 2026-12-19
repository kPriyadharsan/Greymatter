# REST API Contract

All endpoints except `/health` are prefixed with `/api/v1`. Errors use a uniform envelope:

```json
{
  "error": {
    "code": "DOCUMENT_NOT_FOUND",
    "message": "Document '...' not found.",
    "details": {}
  }
}
```

## Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Returns `200` (`ok`) or `503` (`degraded`) with Qdrant readiness, mode, collection, points count, and safe model IDs. |
| `POST` | `/api/v1/documents` | `multipart/form-data` (`file`, optional `tags` JSON array or CSV, optional `overwrite` bool). Returns `201` (`indexed`) or `200` (`skipped`). |
| `GET` | `/api/v1/documents` | Query params: `limit` (1–200), `offset` (>=0), `tag` (exact match). Returns `{ items, total, limit, offset }`. |
| `GET` | `/api/v1/documents/{doc_id}` | Returns metadata summary for a single document or `404`. |
| `DELETE` | `/api/v1/documents/{doc_id}` | Deletes all Qdrant vectors matching `metadata.doc_id`. Returns `{ doc_id, deleted_chunks }`. |
| `POST` | `/api/v1/query` | JSON body `{ question, top_k?, score_threshold?, filters?: { doc_ids?, tags? }, include_snippets? }`. Returns `{ answer, sources[], model, usage, latency_ms }`. |
| `POST` | `/api/v1/query/stream` | Same body as `/api/v1/query`. Streams SSE events: `sources` → `token`* → `done` (or `error`). |

## Status Codes

- `413 FILE_TOO_LARGE` — exceeds `MAX_UPLOAD_MB`
- `415 UNSUPPORTED_FILE_TYPE` — extension not in `.pdf`, `.txt`, `.md`
- `422 INGESTION_ERROR` — empty, unreadable, encrypted, or invalid PDF header
- `404 DOCUMENT_NOT_FOUND` — unknown `doc_id`
- `502 GENERATION_ERROR` — Gemini generation failure
- `503 CONFIGURATION_ERROR` / `VECTOR_STORE_ERROR` — missing API key/model or Qdrant error
