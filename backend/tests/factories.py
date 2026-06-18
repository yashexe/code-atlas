"""Seed helpers shared across tests."""
from datetime import datetime, timedelta, timezone

from app.models import (
    Commit,
    CommitFile,
    Contributor,
    File,
    PRFile,
    PullRequest,
    Repository,
    Review,
)

NOW = datetime(2026, 6, 1, tzinfo=timezone.utc)


def make_repo(db, full_name="acme/widgets") -> Repository:
    owner, name = full_name.split("/")
    repo = Repository(owner=owner, name=name, full_name=full_name, status="ready")
    db.add(repo)
    db.commit()
    return repo


def make_contributor(db, repo, login="alice", **kw) -> Contributor:
    c = Contributor(
        repo_id=repo.id,
        identity_key=f"login:{login}",
        login=login,
        name=login.title(),
        email=f"{login}@example.com",
        **kw,
    )
    db.add(c)
    db.commit()
    return c


def make_file(db, repo, path, language="python", loc=100) -> File:
    f = File(repo_id=repo.id, path=path, language=language, loc=loc)
    db.add(f)
    db.commit()
    return f


def make_commit(
    db, repo, contributor, files, days_ago=1, adds=50, dels=10, is_ai=False, sha=None
) -> Commit:
    commit = Commit(
        repo_id=repo.id,
        sha=sha or f"sha-{contributor.login}-{days_ago}-{adds}-{id(files)}",
        contributor_id=contributor.id,
        authored_at=NOW - timedelta(days=days_ago),
        message="change",
        additions=adds,
        deletions=dels,
        is_ai=is_ai,
    )
    db.add(commit)
    db.flush()
    for f in files:
        db.add(CommitFile(commit_id=commit.id, file_id=f.id, additions=adds, deletions=dels))
    db.commit()
    return commit


def make_pr(db, repo, author, files, number=1, merged=True, adds=100, dels=20) -> PullRequest:
    pr = PullRequest(
        repo_id=repo.id,
        number=number,
        title=f"PR {number}",
        state="merged" if merged else "open",
        author_contributor_id=author.id,
        created_at=NOW - timedelta(days=3),
        merged_at=(NOW - timedelta(days=2)) if merged else None,
        additions=adds,
        deletions=dels,
        changed_files=len(files),
    )
    db.add(pr)
    db.flush()
    for f in files:
        db.add(PRFile(pr_id=pr.id, file_id=f.id, path=f.path, additions=adds, deletions=dels))
    db.commit()
    return pr


def make_review(db, pr, reviewer, days_ago=2) -> Review:
    r = Review(
        pr_id=pr.id,
        reviewer_contributor_id=reviewer.id,
        state="APPROVED",
        submitted_at=NOW - timedelta(days=days_ago),
    )
    db.add(r)
    db.commit()
    return r
