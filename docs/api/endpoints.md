# REST API Contract

All endpoints except `/health` are prefixed with `/api/v1`. Errors return a uniform JSON envelope (`{ "error": { "code", "message", "details" } }`).

## Health

- **`GET /health`** — Returns `200` (`ok`) or `503` (`degraded`) with independent readiness for:
  - `vector_db` (`provider: "Zilliz Cloud"`, `collection`, `ready`, `vector_dim`, `points_count`, `detail`)
  - `database` (`provider: "PostgreSQL"`, `ready`, `migrations_ready`, `server_version`, `detail`)
  - `gemini_configured` (boolean only)
  - `models` (safe identifiers only)

## Documents (PostgreSQL Metadata + Zilliz Vectors)

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/v1/documents` | Upload & ingest `.pdf`, `.txt`, `.md` (`tags`, `overwrite`). Persists version lifecycle in PostgreSQL; vectors in Zilliz Cloud. Returns `201` (`indexed`) or `200` (`skipped`). |
| `GET` | `/api/v1/documents` | Paginated listing from PostgreSQL (`limit`, `offset`, `tag`). |
| `GET` | `/api/v1/documents/{doc_id}` | Single document metadata & status from PostgreSQL. |
| `DELETE` | `/api/v1/documents/{doc_id}` | Marks `deleting` → deletes vectors from Zilliz → deletes relational row only after vector deletion succeeds. |

## Conversations (Neon PostgreSQL)

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/v1/conversations` | Create a new conversation (`title?`). Returns `201`. |
| `GET` | `/api/v1/conversations` | List conversations ordered by `updated_at` desc (`limit`, `offset`). |
| `GET` | `/api/v1/conversations/{conversation_id}` | Return conversation with ordered `messages[]` and validated `citations[]`. |
| `DELETE` | `/api/v1/conversations/{conversation_id}` | Delete conversation and cascade-delete all messages. |

## RAG Query & Streaming

- **`POST /api/v1/query`** — Accepts optional `conversation_id`. Persists user & assistant messages with validated citations when provided.
- **`POST /api/v1/query/stream`** — SSE events (`sources` → `token`* → `done` / `error`). Includes `conversation_id` and citation validation fields in `done`. Persists assistant turn once stream finishes (`complete`, `interrupted`, or `failed`).
