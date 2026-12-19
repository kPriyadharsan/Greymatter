# PSYCHOBOS

Layered Retrieval-Augmented Generation (RAG) service built with:

```text
FastAPI  -->  RAG Package  -->  LangChain  -->  Qdrant + Gemini
```

Managed with `uv` and `pyproject.toml`.

## Quick Start

1. **Install dependencies**

   ```powershell
   uv sync
   ```

2. **Configure environment**

   Copy `.env.example` to `.env` and fill in:
   - `GOOGLE_API_KEY`
   - `GEMINI_CHAT_MODEL` (active Flash-class Gemini model ID enabled on your key)
   - `QDRANT_MODE` (`local`, `memory`, or `server`)

3. **Optional: Run Qdrant via Docker Compose**

   Required if you want concurrent access (e.g., running the CLI while the API server is live):

   ```powershell
   docker compose up -d
   ```

   Then set `QDRANT_MODE=server` in `.env`.

   > **Note:** In `QDRANT_MODE=local`, `qdrant-client` locks `data/qdrant/` for single-process access. Do not run `psychobos ingest` while `psychobos serve` is running against the same local path.

4. **Start the API server**

   ```powershell
   uv run psychobos serve --reload
   ```

   Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

5. **CLI commands**

   ```powershell
   uv run psychobos ingest ./docs --tag onboarding
   uv run psychobos query "How does ingestion work?" --top-k 5
   uv run psychobos docs list
   uv run psychobos docs delete <doc_id>
   ```

## REST API Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Liveness + Qdrant readiness + model config |
| `POST` | `/api/v1/documents` | Upload & ingest `.pdf`, `.txt`, `.md` (`tags`, `overwrite`) |
| `GET` | `/api/v1/documents` | List indexed documents (`limit`, `offset`, `tag`) |
| `GET` | `/api/v1/documents/{doc_id}` | Fetch document metadata |
| `DELETE` | `/api/v1/documents/{doc_id}` | Delete document and all its vectors |
| `POST` | `/api/v1/query` | Grounded Q&A with source citations |
| `POST` | `/api/v1/query/stream` | SSE streaming (`sources` → `token` → `done`) |

## Testing & Linting

Tests use in-memory Qdrant and deterministic fake embeddings/LLM — no API key or Docker required:

```powershell
uv run pytest
uv run ruff check .
```
