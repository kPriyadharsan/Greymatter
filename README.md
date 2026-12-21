# Grey Matter

**Your knowledge, intelligently connected.**

Grey Matter is an AI-powered document intelligence platform that helps you organize, search, and understand your documents through retrieval-augmented generation (RAG).

---

## Features

- Private digital document library with owner-scoped isolation
- PDF, TXT, and Markdown document ingestion
- Semantic search and retrieval-augmented generation
- AI-generated answers grounded in uploaded documents
- Source citations for answer verification
- Document versioning and version history
- Persistent conversation history
- Google OAuth 2.0 authentication (PKCE) with session and CSRF protection
- Streaming AI responses over Server-Sent Events (SSE)

## Architecture

```mermaid
flowchart LR
    Browser["Browser"] --> Frontend["React Frontend<br/>(frontend/)"]
    Frontend --> Backend["FastAPI Backend<br/>(backend/)"]
    Backend --> Gemini["Google Gemini"]
    Backend --> Neon["Neon PostgreSQL<br/>(data & auth)"]
    Backend --> Zilliz["Zilliz Cloud / Milvus<br/>(vector search)"]
```

## Technology Stack

- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS v4
- **Backend:** Python 3.12, FastAPI, SQLAlchemy, Psycopg 3, Alembic
- **AI & Retrieval:** Google Gemini, LangChain, Zilliz Cloud / Milvus
- **Data & Auth:** Neon PostgreSQL, Google OAuth 2.0
- **Deployment:** Vercel (separate frontend and backend projects)

## Project Structure

```text
Greymatter/
├── frontend/       # React application
├── backend/        # FastAPI application
├── packages/
│   └── shared/     # Shared code
├── docs/           # Project documentation
├── scripts/        # Development scripts
├── package.json
└── README.md
```

## Local Development

### Prerequisites

- Node.js and npm
- Python 3.12
- [uv](https://docs.astral.sh/uv/)
- Configured environment variables (Neon PostgreSQL, Zilliz Cloud, Google Gemini, and Google OAuth)

### 1. Install dependencies

```powershell
git clone https://github.com/kPriyadharsan/Greymatter.git
cd Greymatter

npm ci
uv sync --project backend
```

### 2. Configure environment variables

Copy the example templates and fill in your credentials locally (do not commit real `.env` files):

- Root `.env` from [`.env.example`](.env.example) — backend, database, vector store, Gemini, and OAuth settings
- `frontend/.env` from [`frontend/.env.example`](frontend/.env.example) — public frontend settings (leave `VITE_API_BASE_URL` empty locally to use the Vite dev proxy)

### 3. Run the application

Start the backend:

```powershell
uv run --project backend greymatter serve --host 127.0.0.1 --port 8000
```

> On Windows, `greymatter serve` automatically configures `asyncio.SelectorEventLoop` for async Psycopg 3.

In a separate terminal, start the frontend:

```powershell
cd frontend
npm run dev
```

- **Local application:** `http://localhost:5173`
- **Backend health check:** `http://127.0.0.1:8000/health`

## Documentation

- [Vercel deployment guide](docs/deployment/VERCEL_DEPLOYMENT.md)
- [Architecture overview](docs/architecture/overview.md)
- [API endpoints](docs/api/endpoints.md)
- [Google OAuth setup](docs/auth/google-oauth-setup.md)
- [Quota management](docs/architecture/quota-management.md)
- [ADR 0002: Vercel deployment strategy](docs/decisions/0002-vercel-deployment.md)

## Status

Active development — deployment preparation in progress.
