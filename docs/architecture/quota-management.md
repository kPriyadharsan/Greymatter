# Gemini Quota Management

Grey Matter enforces separate, configurable application budgets for **embedding** and **chat** models against the observed Google AI Studio Free Tier limits:

| Model Role | Observed AI Studio Limit | Default App Budget |
| --- | --- | --- |
| **Embedding (`gemini-embedding-001`)** | 100 RPM · 30,000 TPM · 1,000 RPD | `60` RPM · `20,000` TPM · `900` RPD |
| **Chat (`GEMINI_CHAT_MODEL`)** | 5 RPM · 250,000 TPM · 20 RPD | `3` RPM · `200,000` TPM · `15` RPD |

*(Observed limits are snapshots, not permanent Google guarantees — adjust `.env` values to match your actual tier.)*

## Why Batching Alone Is Not Enough
- **RPM** limits requests per minute.
- **TPM** limits input/output tokens per minute. Sending 100 large chunks in one batch still exceeds a 30,000 TPM limit.
- **RPD** limits total requests in a rolling 24-hour window (retries count as requests).

`embeddings_runner.py` dynamically computes each batch using:

`effective_batch = min(GEMINI_EMBEDDING_BATCH_SIZE, 100, available_token_budget)`

Token counts use a conservative local estimator (`ceil((len(text) / 3.0) * 1.25) + 4`) with zero extra token-counting API calls.

## Shared Coordination Across Instances
- `QuotaCoordinator` coordinates global model-level budgets (keyed by a SHA-256 fingerprint of `GOOGLE_API_KEY` + model name, never per user) inside Neon PostgreSQL using `quota_buckets` row locks (`SELECT ... FOR UPDATE`) and rolling `quota_usage_events`.
- If Neon is unavailable and `GEMINI_QUOTA_LOCAL_FALLBACK=true`, the app falls back to a **process-local** in-memory coordinator (not distributed across multiple serverless instances). Set `GEMINI_QUOTA_LOCAL_FALLBACK=false` in strict multi-instance production deployments to fail closed.
