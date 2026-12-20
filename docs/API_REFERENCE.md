# Grey Matter API Reference

Base prefix: `/api/v1` (interactive docs at `/docs`, OpenAPI JSON at `/openapi.json`).

| Method | Path | Purpose | Status Codes |
|---|---|---|---|
| `GET` | `/api/v1/health` | Liveness check (no secrets returned) | `200` |
| `GET` | `/api/v1/docs-info` | OpenAPI paths & safety guarantees | `200` |
| `GET` | `/api/v1/workflows` | List all 6 orchestration definitions | `200` |
| `GET` | `/api/v1/workflows/{workflow_id}` | Single workflow definition | `200`, `404` |
| `POST` | `/api/v1/workflows/{workflow_id}/run` | Execute workflow deterministically | `200`, `404`, `422`, `504` |
| `POST` | `/api/v1/workflows/human-approval/resume` | Resume stateless approval checkpoint | `200`, `422`, `504` |
| `POST` | `/api/v1/sandbox/check` | Evaluate declarative sandbox policy rule | `200`, `422` |

## Example: Run Sequential Workflow

```bash
curl -X POST http://localhost:8000/api/v1/workflows/sequential/run \
  -H "Content-Type: application/json" \
  -d '{"topic": "Event loops"}'
```

## Example: Sandbox Policy Check

```bash
curl -X POST http://localhost:8000/api/v1/sandbox/check \
  -H "Content-Type: application/json" \
  -d '{"operation": "read_file", "target": "/workspace/samples/.env"}'
```

## Error Envelope

All error responses return:

```json
{
  "error": {
    "code": "WORKFLOW_NOT_FOUND",
    "message": "Unknown workflow 'invalid'.",
    "details": {}
  }
}
```
