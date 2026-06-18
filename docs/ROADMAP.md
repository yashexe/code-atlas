# Roadmap

## M0 — MVP (this repository)

- GitHub integration: clone/fetch, PRs, reviews, OAuth login + dev mode
- Ingestion pipeline: history, scan, symbols, Python/JS/TS dependency graph
- Weighted ownership engine (recency, proportion, PR, review components)
- Knowledge concentration: HHI, bus factor, AI-vs-human share
- PR risk scoring with explainable factor breakdown
- Reviewer recommendation engine
- Interactive map: directory-semantic zoom, 5 lenses, detail panels, PR dashboard
- Continuous refresh via worker-scheduled re-ingestion
- Docker-compose deployment, SQL migrations, pytest suite

## M1 — Fidelity

- Tree-sitter parsing: precise symbols, call graphs, cross-file references for more
  languages (Go, Java, Rust, C#); symbol-level dependency edges
- GitHub App + webhooks: push/PR events replace polling refresh; PR risk comments
  posted directly on pull requests
- Identity resolution: merge contributor identities across emails/logins (heuristics + manual merge UI)
- Incremental ingestion (only new commits since `head_sha`)

## M2 — Team intelligence

- Knowledge-loss simulation ("what does the org forget if X leaves?")
- Onboarding paths: generated reading orders for a subsystem
- Ownership trends over time; decay alerts when a hotspot's bus factor drops
- AI-contribution provenance upgrade: agent attestation headers, model/tool breakdown
- Slack/email digests for risk and concentration regressions

## M3 — Scale & product

- Multi-repo organizations: cross-repo dependency edges, org-level atlas
- Background embedding index for natural-language questions over the map
- SaaS hardening: org/team RBAC, audit log, rate-limit-aware ingestion, horizontal workers
- Monorepo performance: sampled rendering, server-side graph tiling (true map tiles)
