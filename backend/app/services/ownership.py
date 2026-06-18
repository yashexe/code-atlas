"""Weighted ownership model. See docs/OWNERSHIP_MODEL.md.

ownership(file, contributor) =
    0.35 · recency-weighted modification frequency
  + 0.25 · proportion of line changes
  + 0.20 · merged-PR involvement
  + 0.20 · review participation

Components with no data for a file have their weight redistributed over the
components that do, so repos without PR data still get well-defined scores.
"""
import math
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..models import (
    Commit,
    CommitFile,
    File,
    OwnershipScore,
    PRFile,
    PullRequest,
    Review,
)

WEIGHTS = {"recency": 0.35, "proportion": 0.25, "prs": 0.20, "reviews": 0.20}
HALF_LIFE_DAYS = 90.0
MIN_SCORE = 0.001  # drop negligible shares to keep the table small


def decay(age_days: float) -> float:
    return math.exp(-math.log(2) * max(age_days, 0.0) / HALF_LIFE_DAYS)


def age_days(now: datetime, then: datetime | None) -> float:
    if then is None:
        return 365.0 * 10
    if then.tzinfo is None:
        then = then.replace(tzinfo=timezone.utc)
    return (now - then).total_seconds() / 86400.0


def blend(per_contributor: dict[int, dict[str, float]]) -> dict[int, dict]:
    """per_contributor: {contributor_id: {component: raw_value}} for ONE file.
    Returns {contributor_id: {"score": s, "components": {component: share}}}
    with scores summing to 1 across contributors (if any data exists)."""
    totals = {k: 0.0 for k in WEIGHTS}
    for vals in per_contributor.values():
        for k in WEIGHTS:
            totals[k] += vals.get(k, 0.0)

    active = [k for k in WEIGHTS if totals[k] > 0]
    if not active:
        return {}
    weight_sum = sum(WEIGHTS[k] for k in active)

    out: dict[int, dict] = {}
    for cid, vals in per_contributor.items():
        shares = {k: (vals.get(k, 0.0) / totals[k] if totals[k] > 0 else 0.0) for k in WEIGHTS}
        score = sum(WEIGHTS[k] / weight_sum * shares[k] for k in active)
        if score >= MIN_SCORE:
            out[cid] = {"score": score, "components": {k: round(shares[k], 4) for k in WEIGHTS}}
    return out


def compute_repo_ownership(db: Session, repo_id: int, now: datetime | None = None) -> int:
    """Recompute ownership scores for every live file in a repo. Returns row count."""
    now = now or datetime.now(timezone.utc)

    file_ids = {
        f.id for f in db.query(File.id).filter(File.repo_id == repo_id, File.is_deleted == False)  # noqa: E712
    }
    # raw[file_id][contributor_id][component] = value
    raw: dict[int, dict[int, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))

    commit_rows = (
        db.query(
            CommitFile.file_id,
            Commit.contributor_id,
            Commit.authored_at,
            CommitFile.additions,
            CommitFile.deletions,
        )
        .join(Commit, CommitFile.commit_id == Commit.id)
        .filter(Commit.repo_id == repo_id)
        .all()
    )
    for fid, cid, authored_at, adds, dels in commit_rows:
        if fid not in file_ids:
            continue
        cell = raw[fid][cid]
        cell["recency"] = cell.get("recency", 0.0) + decay(age_days(now, authored_at))
        cell["proportion"] = cell.get("proportion", 0.0) + (adds or 0) + (dels or 0)

    pr_rows = (
        db.query(PRFile.file_id, PullRequest.author_contributor_id)
        .join(PullRequest, PRFile.pr_id == PullRequest.id)
        .filter(PullRequest.repo_id == repo_id, PullRequest.merged_at != None)  # noqa: E711
        .all()
    )
    for fid, author_id in pr_rows:
        if fid in file_ids and author_id is not None:
            cell = raw[fid][author_id]
            cell["prs"] = cell.get("prs", 0.0) + 1.0

    review_rows = (
        db.query(PRFile.file_id, Review.reviewer_contributor_id)
        .join(Review, Review.pr_id == PRFile.pr_id)
        .join(PullRequest, PRFile.pr_id == PullRequest.id)
        .filter(PullRequest.repo_id == repo_id)
        .all()
    )
    for fid, reviewer_id in review_rows:
        if fid in file_ids:
            cell = raw[fid][reviewer_id]
            cell["reviews"] = cell.get("reviews", 0.0) + 1.0

    db.query(OwnershipScore).filter(OwnershipScore.repo_id == repo_id).delete()
    count = 0
    for fid, per_contributor in raw.items():
        for cid, result in blend(per_contributor).items():
            db.add(
                OwnershipScore(
                    repo_id=repo_id,
                    file_id=fid,
                    contributor_id=cid,
                    score=result["score"],
                    components=result["components"],
                )
            )
            count += 1
    db.commit()
    return count
