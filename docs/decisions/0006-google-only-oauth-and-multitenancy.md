# ADR 0006: Google-Only OAuth, Opaque Sessions & Multi-Tenant Isolation

## Status
Accepted

## Decision
- **Google OpenID Connect only** via Authorization Code + PKCE (`S256`) + nonce (`authlib` + `joserfc`). Zero passwords, OTP, magic links, guest accounts, or other providers.
- Identity is keyed strictly on Google's stable `sub` claim (`users.google_sub`), never by email matching.
- **Opaque server-managed sessions** stored as SHA-256 hashes in `user_sessions` (no JWTs in `localStorage`). Cookies are `HttpOnly`, configurable `Secure`/`SameSite`, rotated on login, and revoked on logout.
- **CSRF protection:** exact `Origin` validation plus double-submit `X-CSRF-Token` header on all state-changing routes.
- **Multi-tenant isolation:**
  - `documents.user_id` and `conversations.user_id` (nullable for legacy records; never auto-assigned).
  - User-scoped deterministic `doc_id = uuid5(NAMESPACE, f"doc:{user_id}:{content_hash}")` plus partial unique index on `(user_id, content_hash) WHERE user_id IS NOT NULL`.
  - Nullable `user_id` (`VARCHAR(128)`) scalar field in Zilliz Cloud Milvus schema; every search enforces `user_id == "<verified_session_user_id>"` and refuses to run without it.
  - Explicit admin CLI `greymatter auth claim-legacy --user-id <UUID> [--dry-run | --apply --yes]` to inspect and claim legacy NULL-owned data.
- **Progressive frontend UX:** pages are publicly browsable with zero private data leakage; protected actions trigger the minimal Google-only sign-in modal.
