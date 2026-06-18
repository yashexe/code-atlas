"""Ingestion pipeline: clone → history → scan → dependencies → PRs → analyze.

Stages commit incrementally and are idempotent (upserts keyed on natural keys),
so a re-ingest converges to current state and a crash is recovered by simply
re-running the job.
"""
import os
import re
import subprocess
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..config import settings
from ..models import (
    Commit,
    CommitFile,
    Contributor,
    Dependency,
    File,
    Job,
    PRFile,
    PullRequest,
    Repository,
    Review,
    Symbol,
)
from ..services import ai_detection
from ..services.knowledge import compute_file_metrics
from ..services.ownership import compute_repo_ownership
from ..services.risk import compute_pr_risk
from . import deps as deps_mod
from .gitlog import current_branch, git, head_sha, read_history
from .github_api import GitHubClient, GitHubError
from .scanner import scan_worktree

NOREPLY_RE = re.compile(r"^(?:\d+\+)?([A-Za-z0-9-]+)@users\.noreply\.github\.com$", re.I)
MAX_PR_DETAIL = 100  # PRs whose files/reviews are fetched per run


def _progress(db: Session, job: Job, progress: float, message: str) -> None:
    job.progress = progress
    job.message = message
    db.commit()


def _clone_url(full_name: str, token: str | None) -> str:
    if token:
        return f"https://x-access-token:{token}@github.com/{full_name}.git"
    return f"https://github.com/{full_name}.git"


def ensure_clone(repo: Repository, token: str | None) -> str:
    os.makedirs(settings.clone_dir, exist_ok=True)
    repo_dir = os.path.join(settings.clone_dir, repo.full_name.replace("/", "__"))
    if os.path.isdir(os.path.join(repo_dir, ".git")):
        git(repo_dir, "remote", "set-url", "origin", _clone_url(repo.full_name, token))
        git(repo_dir, "fetch", "origin", "--prune")
        branch = repo.default_branch or current_branch(repo_dir)
        git(repo_dir, "reset", "--hard", f"origin/{branch}")
    else:
        result = subprocess.run(
            ["git", "clone", _clone_url(repo.full_name, token), repo_dir],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            # never leak a token into stored errors
            err = result.stderr.replace(token, "***") if token else result.stderr
            raise RuntimeError(f"clone failed: {err.strip()[:500]}")
    return repo_dir


class ContributorCache:
    """Upsert contributors by stable identity key, merging commit identities
    (name/email) with GitHub identities (login) via noreply-email heuristics."""

    def __init__(self, db: Session, repo_id: int):
        self.db = db
        self.repo_id = repo_id
        self.by_key: dict[str, Contributor] = {
            c.identity_key: c
            for c in db.query(Contributor).filter(Contributor.repo_id == repo_id)
        }

    @staticmethod
    def identity_key(name: str | None, email: str | None, login: str | None) -> str:
        if not login and email:
            m = NOREPLY_RE.match(email.strip())
            if m:
                login = m.group(1)
        if login:
            return f"login:{login.lower()}"
        if email and email.strip():
            return email.strip().lower()
        return f"name:{(name or 'unknown').strip().lower()}"

    def get_or_create(
        self,
        name: str | None = None,
        email: str | None = None,
        login: str | None = None,
        avatar_url: str | None = None,
    ) -> Contributor:
        key = self.identity_key(name, email, login)
        c = self.by_key.get(key)
        if c is None:
            c = Contributor(
                repo_id=self.repo_id,
                identity_key=key,
                login=login or (key[6:] if key.startswith("login:") else None),
                name=name,
                email=email,
                avatar_url=avatar_url,
                is_bot=ai_detection.is_bot_identity(name or login, email),
                is_ai=ai_detection.is_ai_identity(name or login, email),
            )
            self.db.add(c)
            self.db.flush()
            self.by_key[key] = c
        else:
            if login and not c.login:
                c.login = login
            if name and not c.name:
                c.name = name
            if avatar_url and not c.avatar_url:
                c.avatar_url = avatar_url
        return c


class FileCache:
    def __init__(self, db: Session, repo_id: int):
        self.db = db
        self.repo_id = repo_id
        self.by_path: dict[str, File] = {
            f.path: f for f in db.query(File).filter(File.repo_id == repo_id)
        }

    def get_or_create(self, path: str) -> File:
        f = self.by_path.get(path)
        if f is None:
            f = File(repo_id=self.repo_id, path=path, is_deleted=True)
            self.db.add(f)
            self.db.flush()
            self.by_path[path] = f
        return f


def ingest_history(db: Session, repo: Repository, repo_dir: str,
                   contributors: ContributorCache, files: FileCache) -> None:
    existing_shas = {
        sha for (sha,) in db.query(Commit.sha).filter(Commit.repo_id == repo.id)
    }
    parsed = read_history(repo_dir, settings.max_commits)
    for i, pc in enumerate(parsed):
        if pc.sha in existing_shas:
            continue
        contributor = contributors.get_or_create(name=pc.author_name, email=pc.author_email)
        is_ai, signals = ai_detection.classify_commit(pc.author_name, pc.author_email, pc.message)
        commit = Commit(
            repo_id=repo.id,
            sha=pc.sha,
            contributor_id=contributor.id,
            authored_at=pc.authored_at,
            message=pc.message[:2000],
            additions=sum(a for _, a, _ in pc.files),
            deletions=sum(d for _, _, d in pc.files),
            is_ai=is_ai,
            ai_signals=signals,
        )
        db.add(commit)
        db.flush()
        for path, adds, dels in pc.files:
            f = files.get_or_create(path)
            db.add(CommitFile(commit_id=commit.id, file_id=f.id, additions=adds, deletions=dels))
        if i % 200 == 199:
            db.commit()
    db.commit()


def ingest_worktree(db: Session, repo: Repository, repo_dir: str, files: FileCache) -> None:
    scanned = scan_worktree(repo_dir)
    live_paths = set()
    for sf in scanned:
        live_paths.add(sf.path)
        f = files.get_or_create(sf.path)
        f.language = sf.language
        f.loc = sf.loc
        f.is_deleted = False
        db.query(Symbol).filter(Symbol.file_id == f.id).delete()
        for name, kind, line in sf.symbols:
            db.add(Symbol(file_id=f.id, name=name, kind=kind, line=line))
    for path, f in files.by_path.items():
        if path not in live_paths:
            f.is_deleted = True
    db.commit()


def ingest_dependencies(db: Session, repo: Repository, repo_dir: str, files: FileCache) -> None:
    sources: dict[str, tuple[str | None, str]] = {}
    for path, f in files.by_path.items():
        if f.is_deleted or f.language not in ("python", "javascript", "typescript"):
            continue
        full = os.path.join(repo_dir, path)
        try:
            with open(full, encoding="utf-8", errors="replace") as fh:
                sources[path] = (f.language, fh.read())
        except OSError:
            continue

    edges = deps_mod.extract_dependencies(sources)
    db.query(Dependency).filter(Dependency.repo_id == repo.id).delete()
    db.flush()
    seen: set[tuple[int, str]] = set()
    for src_path, dst_path, raw in edges:
        src = files.by_path[src_path]
        if (src.id, raw) in seen:
            continue
        seen.add((src.id, raw))
        dst = files.by_path.get(dst_path) if dst_path else None
        db.add(
            Dependency(
                repo_id=repo.id,
                src_file_id=src.id,
                dst_file_id=dst.id if dst else None,
                target=raw[:1024],
                external=dst is None,
            )
        )
    db.commit()


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def ingest_pull_requests(db: Session, repo: Repository, token: str | None,
                         contributors: ContributorCache, files: FileCache) -> str | None:
    """Returns a note string if PR ingestion was skipped/limited."""
    if not token:
        return "PR/review signals skipped: no GitHub token configured"
    gh = GitHubClient(token)
    try:
        pulls = gh.list_pulls(repo.full_name, settings.max_prs)
        existing = {
            pr.number: pr
            for pr in db.query(PullRequest).filter(PullRequest.repo_id == repo.id)
        }
        detail_budget = MAX_PR_DETAIL
        for data in pulls:
            number = data["number"]
            author = data.get("user") or {}
            author_contrib = None
            if author.get("login"):
                author_contrib = contributors.get_or_create(
                    login=author["login"], avatar_url=author.get("avatar_url")
                )
            pr = existing.get(number)
            if pr is None:
                pr = PullRequest(repo_id=repo.id, number=number)
                db.add(pr)
                existing[number] = pr
            pr.title = (data.get("title") or "")[:2000]
            pr.state = "merged" if data.get("merged_at") else data.get("state", "open")
            pr.author_contributor_id = author_contrib.id if author_contrib else None
            pr.created_at = _parse_dt(data.get("created_at"))
            pr.merged_at = _parse_dt(data.get("merged_at"))
            db.flush()

            # Closed PRs that already have file rows can't change; skip refetch.
            has_files = db.query(PRFile.id).filter(PRFile.pr_id == pr.id).first() is not None
            if detail_budget <= 0 or (has_files and pr.state in ("merged", "closed")):
                continue
            detail_budget -= 1

            pr_file_data = gh.list_pull_files(repo.full_name, number)
            pr.additions = sum(f.get("additions", 0) for f in pr_file_data)
            pr.deletions = sum(f.get("deletions", 0) for f in pr_file_data)
            pr.changed_files = len(pr_file_data)
            db.query(PRFile).filter(PRFile.pr_id == pr.id).delete()
            for fd in pr_file_data:
                path = fd.get("filename", "")
                known = files.by_path.get(path)
                db.add(
                    PRFile(
                        pr_id=pr.id,
                        file_id=known.id if known else None,
                        path=path[:1024],
                        additions=fd.get("additions", 0),
                        deletions=fd.get("deletions", 0),
                    )
                )

            db.query(Review).filter(Review.pr_id == pr.id).delete()
            seen_reviews: set[tuple] = set()
            for rv in gh.list_reviews(repo.full_name, number):
                user = rv.get("user") or {}
                if not user.get("login"):
                    continue
                reviewer = contributors.get_or_create(
                    login=user["login"], avatar_url=user.get("avatar_url")
                )
                key = (pr.id, reviewer.id, rv.get("submitted_at"))
                if key in seen_reviews:
                    continue
                seen_reviews.add(key)
                db.add(
                    Review(
                        pr_id=pr.id,
                        reviewer_contributor_id=reviewer.id,
                        state=rv.get("state", "COMMENTED"),
                        submitted_at=_parse_dt(rv.get("submitted_at")),
                    )
                )
            db.commit()
        db.commit()
        return None
    except GitHubError as exc:
        db.commit()
        return f"PR ingestion limited: {exc}"
    finally:
        gh.close()


def run_ingest(db: Session, repo: Repository, job: Job, token: str | None = None) -> None:
    token = token or settings.github_token
    repo.status = "ingesting"
    repo.error = None
    db.commit()
    try:
        _progress(db, job, 0.05, "cloning repository")
        repo_dir = ensure_clone(repo, token)
        repo.default_branch = current_branch(repo_dir)
        repo.head_sha = head_sha(repo_dir)

        contributors = ContributorCache(db, repo.id)
        files = FileCache(db, repo.id)

        _progress(db, job, 0.15, "reading commit history")
        ingest_history(db, repo, repo_dir, contributors, files)

        _progress(db, job, 0.45, "scanning worktree")
        ingest_worktree(db, repo, repo_dir, files)

        _progress(db, job, 0.60, "building dependency graph")
        ingest_dependencies(db, repo, repo_dir, files)

        _progress(db, job, 0.70, "fetching pull requests")
        note = ingest_pull_requests(db, repo, token, contributors, files)
        notes = dict(repo.notes or {})
        if note:
            notes["prs"] = note
        else:
            notes.pop("prs", None)
        repo.notes = notes

        _progress(db, job, 0.85, "computing ownership and risk")
        compute_repo_ownership(db, repo.id)
        compute_file_metrics(db, repo.id)
        compute_pr_risk(db, repo.id)

        repo.status = "ready"
        repo.last_ingested_at = datetime.now(timezone.utc)
        job.status = "done"
        job.progress = 1.0
        job.message = "complete"
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:
        db.rollback()
        repo.status = "error"
        repo.error = str(exc)[:2000]
        job.status = "error"
        job.error = str(exc)[:2000]
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
        raise
