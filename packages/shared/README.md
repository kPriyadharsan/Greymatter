# Shared Contracts (`packages/shared`)

Reserved for cross-app schemas and contracts shared between `apps/web` and `apps/api`.

Currently, TypeScript DTOs live directly in `apps/web/src/types/api.ts` and mirror the
FastAPI Pydantic models in `apps/api/src/psychobos/api/schemas.py`.

## Planned Future Additions

- Generated OpenAPI schema snapshot (`openapi.json`) exported from FastAPI
- Auto-generated TypeScript client/types (e.g., `openapi-typescript`) once endpoints stabilize
- Shared validation constants (allowed extensions, upload limits, error codes)
