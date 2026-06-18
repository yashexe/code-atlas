-- Code Atlas initial schema
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    github_id INTEGER UNIQUE,
    login VARCHAR(255) NOT NULL UNIQUE,
    name VARCHAR(255),
    avatar_url VARCHAR(512),
    access_token VARCHAR(512),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS repositories (
    id SERIAL PRIMARY KEY,
    owner VARCHAR(255) NOT NULL,
    name VARCHAR(255) NOT NULL,
    full_name VARCHAR(512) NOT NULL UNIQUE,
    default_branch VARCHAR(255) NOT NULL DEFAULT 'main',
    head_sha VARCHAR(64),
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    error TEXT,
    notes JSON NOT NULL DEFAULT '{}',
    last_ingested_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS contributors (
    id SERIAL PRIMARY KEY,
    repo_id INTEGER NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    identity_key VARCHAR(512) NOT NULL,
    login VARCHAR(255),
    name VARCHAR(255),
    email VARCHAR(512),
    avatar_url VARCHAR(512),
    is_bot BOOLEAN NOT NULL DEFAULT FALSE,
    is_ai BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (repo_id, identity_key)
);
CREATE INDEX IF NOT EXISTS ix_contributors_repo ON contributors(repo_id);

CREATE TABLE IF NOT EXISTS files (
    id SERIAL PRIMARY KEY,
    repo_id INTEGER NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    path VARCHAR(1024) NOT NULL,
    language VARCHAR(64),
    loc INTEGER NOT NULL DEFAULT 0,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (repo_id, path)
);
CREATE INDEX IF NOT EXISTS ix_files_repo ON files(repo_id);

CREATE TABLE IF NOT EXISTS symbols (
    id SERIAL PRIMARY KEY,
    file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    name VARCHAR(512) NOT NULL,
    kind VARCHAR(32) NOT NULL,
    line INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_symbols_file ON symbols(file_id);

CREATE TABLE IF NOT EXISTS commits (
    id SERIAL PRIMARY KEY,
    repo_id INTEGER NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    sha VARCHAR(64) NOT NULL,
    contributor_id INTEGER NOT NULL REFERENCES contributors(id) ON DELETE CASCADE,
    authored_at TIMESTAMPTZ NOT NULL,
    message TEXT NOT NULL DEFAULT '',
    additions INTEGER NOT NULL DEFAULT 0,
    deletions INTEGER NOT NULL DEFAULT 0,
    is_ai BOOLEAN NOT NULL DEFAULT FALSE,
    ai_signals JSON NOT NULL DEFAULT '[]',
    UNIQUE (repo_id, sha)
);
CREATE INDEX IF NOT EXISTS ix_commits_repo ON commits(repo_id);
CREATE INDEX IF NOT EXISTS ix_commits_contributor ON commits(contributor_id);

CREATE TABLE IF NOT EXISTS commit_files (
    id SERIAL PRIMARY KEY,
    commit_id INTEGER NOT NULL REFERENCES commits(id) ON DELETE CASCADE,
    file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    additions INTEGER NOT NULL DEFAULT 0,
    deletions INTEGER NOT NULL DEFAULT 0,
    UNIQUE (commit_id, file_id)
);
CREATE INDEX IF NOT EXISTS ix_commit_files_commit ON commit_files(commit_id);
CREATE INDEX IF NOT EXISTS ix_commit_files_file ON commit_files(file_id);

CREATE TABLE IF NOT EXISTS pull_requests (
    id SERIAL PRIMARY KEY,
    repo_id INTEGER NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    number INTEGER NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    state VARCHAR(16) NOT NULL DEFAULT 'open',
    author_contributor_id INTEGER REFERENCES contributors(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ,
    merged_at TIMESTAMPTZ,
    additions INTEGER NOT NULL DEFAULT 0,
    deletions INTEGER NOT NULL DEFAULT 0,
    changed_files INTEGER NOT NULL DEFAULT 0,
    risk_score DOUBLE PRECISION,
    risk_factors JSON NOT NULL DEFAULT '{}',
    UNIQUE (repo_id, number)
);
CREATE INDEX IF NOT EXISTS ix_prs_repo ON pull_requests(repo_id);

CREATE TABLE IF NOT EXISTS pr_files (
    id SERIAL PRIMARY KEY,
    pr_id INTEGER NOT NULL REFERENCES pull_requests(id) ON DELETE CASCADE,
    file_id INTEGER REFERENCES files(id) ON DELETE SET NULL,
    path VARCHAR(1024) NOT NULL,
    additions INTEGER NOT NULL DEFAULT 0,
    deletions INTEGER NOT NULL DEFAULT 0,
    UNIQUE (pr_id, path)
);
CREATE INDEX IF NOT EXISTS ix_pr_files_pr ON pr_files(pr_id);

CREATE TABLE IF NOT EXISTS reviews (
    id SERIAL PRIMARY KEY,
    pr_id INTEGER NOT NULL REFERENCES pull_requests(id) ON DELETE CASCADE,
    reviewer_contributor_id INTEGER NOT NULL REFERENCES contributors(id) ON DELETE CASCADE,
    state VARCHAR(32) NOT NULL DEFAULT 'COMMENTED',
    submitted_at TIMESTAMPTZ,
    UNIQUE (pr_id, reviewer_contributor_id, submitted_at)
);
CREATE INDEX IF NOT EXISTS ix_reviews_pr ON reviews(pr_id);
CREATE INDEX IF NOT EXISTS ix_reviews_reviewer ON reviews(reviewer_contributor_id);

CREATE TABLE IF NOT EXISTS dependencies (
    id SERIAL PRIMARY KEY,
    repo_id INTEGER NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    src_file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    dst_file_id INTEGER REFERENCES files(id) ON DELETE CASCADE,
    target VARCHAR(1024) NOT NULL,
    external BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (src_file_id, target)
);
CREATE INDEX IF NOT EXISTS ix_dependencies_repo ON dependencies(repo_id);
CREATE INDEX IF NOT EXISTS ix_dependencies_src ON dependencies(src_file_id);

CREATE TABLE IF NOT EXISTS ownership_scores (
    id SERIAL PRIMARY KEY,
    repo_id INTEGER NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    contributor_id INTEGER NOT NULL REFERENCES contributors(id) ON DELETE CASCADE,
    score DOUBLE PRECISION NOT NULL DEFAULT 0,
    components JSON NOT NULL DEFAULT '{}',
    UNIQUE (file_id, contributor_id)
);
CREATE INDEX IF NOT EXISTS ix_ownership_repo ON ownership_scores(repo_id);
CREATE INDEX IF NOT EXISTS ix_ownership_file ON ownership_scores(file_id);
CREATE INDEX IF NOT EXISTS ix_ownership_contributor ON ownership_scores(contributor_id);

CREATE TABLE IF NOT EXISTS file_metrics (
    file_id INTEGER PRIMARY KEY REFERENCES files(id) ON DELETE CASCADE,
    repo_id INTEGER NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    bus_factor INTEGER NOT NULL DEFAULT 0,
    hhi DOUBLE PRECISION NOT NULL DEFAULT 0,
    ai_share DOUBLE PRECISION NOT NULL DEFAULT 0,
    churn_30d INTEGER NOT NULL DEFAULT 0,
    churn_90d INTEGER NOT NULL DEFAULT 0,
    total_commits INTEGER NOT NULL DEFAULT 0,
    total_changes INTEGER NOT NULL DEFAULT 0,
    top_owner_id INTEGER REFERENCES contributors(id) ON DELETE SET NULL,
    top_owner_share DOUBLE PRECISION NOT NULL DEFAULT 0,
    last_modified_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_file_metrics_repo ON file_metrics(repo_id);

CREATE TABLE IF NOT EXISTS jobs (
    id SERIAL PRIMARY KEY,
    repo_id INTEGER NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    type VARCHAR(32) NOT NULL DEFAULT 'ingest',
    status VARCHAR(16) NOT NULL DEFAULT 'queued',
    progress DOUBLE PRECISION NOT NULL DEFAULT 0,
    message VARCHAR(512),
    error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS ix_jobs_repo ON jobs(repo_id);
