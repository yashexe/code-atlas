# Code Atlas

**Google Maps for software systems.** Code Atlas ingests GitHub repositories and continuously
builds a knowledge graph — files, modules, symbols, dependencies, commits, pull requests,
contributors — then renders it as an interactive, zoomable map with analytical lenses:

- **Ownership** — who actually understands each part of the system (weighted model, not commit count)
- **Knowledge concentration** — bus factor and Herfindahl concentration per file/module
- **AI share** — estimated AI-agent vs. human contribution per component
- **Activity** — churn and modification recency
- **Risk** — composite structural risk, plus per-PR risk scoring
- **Reviewer recommendations** — who should review a given change

## Quickstart (Docker)

```bash
cp .env.example .env          # add GITHUB_TOKEN for private repos / PR data
docker compose up --build
```

Open **http://localhost:5173**, add a repository (`owner/name`), and watch the map build.

## Quickstart (bare metal)

Requires: Python 3.11+, Node 20+, Postgres 15+ (or `docker compose up db`).

```bash
# 1. Database
docker compose up -d db

# 2. Backend API
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m app.migrate                 # apply SQL migrations
uvicorn app.main:app --reload --port 8000

# 3. Ingestion worker (second terminal, same venv)
python -m app.ingest.worker

# 4. Frontend (third terminal)
cd frontend
npm install
npm run dev                           # http://localhost:5173
```

## Configuration

All configuration is environment variables (see `.env.example`):

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | local postgres | SQLAlchemy URL |
| `GITHUB_TOKEN` | — | PAT for cloning private repos + PR/review ingestion |
| `AUTH_MODE` | `dev` | `dev` (auto-login) or `github` (OAuth web flow) |
| `GITHUB_CLIENT_ID/SECRET` | — | OAuth app credentials (`AUTH_MODE=github`) |
| `JWT_SECRET` | dev value | session cookie signing — set in production |
| `CLONE_DIR` | `/tmp/code-atlas/repos` | where repos are cloned |
| `MAX_COMMITS` | `5000` | history depth per ingest |
| `MAX_PRS` | `300` | pull requests fetched per ingest |
| `REFRESH_INTERVAL_MIN` | `30` | continuous re-ingestion cadence (0 = off) |

Without `GITHUB_TOKEN`, public repos still ingest fully from git history; PR/review-based
signals are skipped and the ownership model renormalizes over the remaining components.

## Tests

```bash
cd backend && pytest
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md) — system design, data flow, ingestion pipeline
- [Ownership model](docs/OWNERSHIP_MODEL.md) — the weighted scoring math
- [Roadmap](docs/ROADMAP.md) — MVP scope and what comes next

## Repository layout

```
code-atlas/
├── backend/
│   ├── app/
│   │   ├── api/          # FastAPI routers (auth, repos, graph, prs, insights)
│   │   ├── services/     # ownership, knowledge, risk, reviewers, AI detection
│   │   ├── ingest/       # worker, pipeline, git log parser, scanner, deps, GitHub API
│   │   ├── models.py     # SQLAlchemy schema
│   │   └── main.py       # app factory
│   ├── migrations/       # plain SQL, applied by app.migrate
│   └── tests/
├── frontend/             # React + Vite + Cytoscape map UI
├── docs/
└── docker-compose.yml
```
