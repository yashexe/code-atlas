# Architecture

## Overview

```
                 ┌─────────────────────────────────────────────┐
                 │                  Frontend                   │
                 │   React + Vite + Cytoscape (the map UI)     │
                 └──────────────────────┬──────────────────────┘
                                        │ REST (JSON, cookie session)
                 ┌──────────────────────▼──────────────────────┐
                 │                FastAPI backend              │
                 │  auth · repos · graph · prs · insights      │
                 │  services: ownership / knowledge / risk /   │
                 │            reviewers / ai-detection         │
                 └───────┬──────────────────────────┬──────────┘
                         │                          │ jobs table
                 ┌───────▼────────┐        ┌────────▼──────────┐
                 │   PostgreSQL   │◀───────│  Ingestion worker  │
                 └────────────────┘        │  clone → history → │
                                           │  scan → deps →     │
                                           │  PRs → analyze     │
                                           └────────┬──────────┘
                                                    │
                                       git clone / GitHub REST API
```

Three processes share one Postgres database:

1. **API server** (`uvicorn app.main:app`) — serves the frontend's REST API. Enqueues
   ingestion jobs; never does heavy work in-request.
2. **Ingestion worker** (`python -m app.ingest.worker`) — polls the `jobs` table, claims
   jobs atomically, runs the pipeline, writes progress for live UI feedback. Also enqueues
   periodic refresh jobs for continuous updating.
3. **Postgres** — system of record *and* job queue. No Redis/broker: at MVP scale a
   `SELECT … FOR UPDATE SKIP LOCKED`-style claim on a jobs table is simpler, transactional,
   and crash-safe.

## Ingestion pipeline

Each ingest job runs these stages, committing as it goes (a crash resumes at re-ingest):

1. **Clone / fetch** — `git clone` (token-authenticated if available) or `fetch + reset`
   for refresh. Detects default branch and HEAD sha.
2. **History** — parses `git log --numstat` (machine-delimited format, no git library
   needed) into commits, per-file line changes, contributor identities (merged by
   email/noreply-login heuristics), and rename tracking. Each commit is classified for
   AI authorship (bot logins, `Co-authored-by:` AI trailers, generator markers).
3. **Scan** — walks the worktree: language detection, LOC, and lightweight symbol
   extraction (classes/functions) via per-language regexes. Files present in history but
   absent from the worktree are flagged deleted (kept for history, hidden from the map).
4. **Dependencies** — extracts imports (Python, JS/TS) and resolves them to in-repo file
   paths, producing the file-level dependency graph. Unresolvable imports are recorded as
   external.
5. **Pull requests** — GitHub REST: PRs, their changed files, and reviews (skipped without
   a token; downstream models renormalize).
6. **Analyze** — computes ownership scores (see OWNERSHIP_MODEL.md), per-file knowledge
   metrics (bus factor, HHI, AI share, churn), and PR risk scores.

## The map (graph API)

The map is a **directory-hierarchy zoom**: at any prefix, visible nodes are the immediate
children (subdirectories as module nodes, files as leaf nodes); out-of-scope code collapses
into dimmed top-level context nodes. File-level dependency edges are aggregated onto
whatever nodes are visible. This gives true semantic zoom — architecture at the root,
individual files at the bottom — with edge weights preserved at every level.

Node metrics aggregate from file metrics: LOC-weighted concentration, change-weighted AI
share, worst-case bus factor, summed churn, and the dominant owner across contained files.

## Authentication

- `AUTH_MODE=dev` (default): auto-provisioned local user, zero setup.
- `AUTH_MODE=github`: standard OAuth web flow; the backend exchanges the code, upserts the
  user, and sets an httpOnly JWT cookie. The user's OAuth token is used for their repo
  ingestion when no server `GITHUB_TOKEN` is set.

## Deployment

`docker-compose.yml` runs all four containers (db, api, worker, frontend) for local/MVP use.
The same images deploy to any container platform; api and worker scale independently
(workers are safe to run N-of because job claims are atomic). Production checklist: set
`JWT_SECRET`, `AUTH_MODE=github`, persistent volumes for Postgres and `CLONE_DIR`, and put
the API behind TLS.

## Key design decisions

- **Postgres as queue** — fewer moving parts; the jobs table doubles as ingestion progress
  UI state.
- **Regex symbol/dep extraction over tree-sitter** — an order of magnitude less complexity
  for the MVP; the `ingest/deps.py` and `ingest/scanner.py` interfaces are designed so a
  tree-sitter backend can replace them without schema changes (roadmap item).
- **Subprocess git over GitPython** — `git log --numstat` with unit separators is faster,
  dependency-free, and trivially testable.
- **Analysis is derived state** — ownership/metrics/risk tables are fully recomputed each
  ingest from raw facts (commits/PRs/reviews), so the model can evolve without migration
  of derived data.
