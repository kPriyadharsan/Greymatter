# ADR 0001: Monorepo Structure

## Status
Accepted

## Context
PSYCHOBOS started as a standalone Python package (`src/psychobos/`) with `tests/` at the root. Adding a React + Vite frontend (`apps/web/`) required clear separation of concerns while preserving `uv`-based Python tooling and working CLI commands.

## Decision
- Place the backend under `apps/api/src/psychobos/` with tests in `apps/api/tests/`.
- Keep `pyproject.toml` and `uv.lock` at the repo root configured with `packages = ["apps/api/src/psychobos"]` and `testpaths = ["apps/api/tests"]` so a single virtual environment drives API, CLI, tests, and linting.
- Place the React + Vite + TypeScript frontend under `apps/web/` managed via npm workspaces from the root `package.json`.
- Place configuration under `apps/api/src/psychobos/core/config.py`.
- Avoid empty placeholder `models/` or `services/` directories because `rag/models.py`, `api/schemas.py`, and `rag/service.py` already hold those responsibilities cleanly.
- Preserve `apps/api/src/psychobos/cli/` so existing CLI commands continue working unchanged.
- Reserve `packages/shared/` for future OpenAPI-generated TypeScript contracts.
