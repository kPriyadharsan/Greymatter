# Grey Matter — Vercel Deployment Guide (Two Independent Projects)

Deploy the **Grey Matter — AI Agent Orchestration Playground** `frontend/` and `backend/` apps from the **same Git repository** as **two separate Vercel projects**.

## Project 1 — Backend (FastAPI / Python Runtime)

- **Root Directory:** `backend`
- **Framework Preset:** FastAPI (zero-config auto-detected via `backend/app/main.py` exporting `app` and `backend/pyproject.toml` `[tool.vercel] entrypoint = "app.main:app"`)
- **Python Version:** `3.12` (declared in `backend/.python-version`)
- **Dependencies:** `backend/requirements.txt` and `backend/pyproject.toml`
- **Environment Variables:**
  - `APP_ENV=production`
  - `LOG_LEVEL=INFO`
  - `CORS_ORIGINS=https://<your-frontend-project>.vercel.app`
  - `SESSION_COOKIE_SECURE=true` *(when OAuth is implemented)*

Add Gemini, Zilliz, Neon, OAuth, or R2 credentials only when those integrations are implemented. See [ENVIRONMENT_VARIABLES.md](ENVIRONMENT_VARIABLES.md) for the complete variable reference.

No Uvicorn process management or `vercel.json` builds array is required on Vercel's current Python runtime.

## Project 2 — Frontend (React + Vite)

- **Root Directory:** `frontend`
- **Framework Preset:** Vite
- **Build Command:** `npm run build`
- **Output Directory:** `dist`
- **SPA Routing:** Handled by `frontend/vercel.json` rewrite (`/(.*) -> /index.html`)
- **Environment Variables:**
  - `VITE_API_BASE_URL=https://<your-backend-project>.vercel.app`
  - `VITE_APP_NAME=Grey Matter`
  - `VITE_APP_ENV=production`

Never place server-side secrets in frontend Vercel environment variables.

## Preview Deployments & CORS

- Never set `CORS_ORIGINS=*` in production (the backend strips `*` when `APP_ENV=production`).
- To test a preview frontend URL, add the exact preview origin to the backend's `CORS_ORIGINS` comma-separated list for the Preview environment only.

## Post-Deployment Verification

1. Backend health: `GET https://<your-backend-project>.vercel.app/api/v1/health`
2. Backend OpenAPI docs: `GET https://<your-backend-project>.vercel.app/docs`
3. Frontend app: `https://<your-frontend-project>.vercel.app`
   - Confirm header badge shows **API Online**.
   - Run **Sequential**, **Parallel**, **Conditional**, **Loop & Retry**, **Human Approval** (approve & reject), **Combined**, and **Sandbox Simulator**.

## Manual Dashboard Updates (Rebranding)

Changing branding files inside the repository does not automatically rename external services:
- In **Vercel Project Settings**, update project display names and custom domains manually if desired while keeping **Root Directory** set to `frontend` and `backend` respectively.
- In **GitHub**, confirm the repository name (`Greymatter`) and social preview image match the new brand.

## Troubleshooting

- **API Offline / CORS error:** Ensure `VITE_API_BASE_URL` has no trailing slash and matches the exact backend URL, and `CORS_ORIGINS` matches the exact frontend origin (`https://...`).
- **404 on frontend refresh:** Confirm `frontend/vercel.json` is committed and Root Directory is set to `frontend`.
