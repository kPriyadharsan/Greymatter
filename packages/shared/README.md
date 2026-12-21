# Shared Contracts (`packages/shared`)

Reserved for cross-app schemas and contracts shared between `frontend/` and `backend/`.

Currently, TypeScript DTOs live directly in `frontend/src/types/api.ts` and mirror the
FastAPI Pydantic models in `backend/greymatter/api/schemas.py`.

## Planned Future Additions

- Generated OpenAPI schema snapshot (`openapi.json`) exported from FastAPI
- Auto-generated TypeScript client/types (e.g., `openapi-typescript`) once endpoints stabilize
- Shared validation constants (allowed extensions, upload limits, error codes)
