from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..db import get_db
from ..models import (
    Commit,
    Contributor,
    File,
    FileMetrics,
    OwnershipScore,
    PullRequest,
    Repository,
    User,
)

router = APIRouter()


@router.get("/{repo_id}/insights")
def insights(
    repo_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(404, "repository not found")

    files = {
        f.id: f
        for f in db.query(File).filter(File.repo_id == repo_id, File.is_deleted == False)  # noqa: E712
    }
    metrics = [
        m
        for m in db.query(FileMetrics).filter(FileMetrics.repo_id == repo_id)
        if m.file_id in files
    ]

    def file_row(m: FileMetrics) -> dict:
        return {
            "path": files[m.file_id].path,
            "hhi": round(m.hhi, 3),
            "bus_factor": m.bus_factor,
            "ai_share": round(m.ai_share, 3),
            "churn_90d": m.churn_90d,
            "total_commits": m.total_commits,
        }

    hotspots = sorted(metrics, key=lambda m: m.hhi * (1 + m.churn_90d), reverse=True)[:10]
    knowledge_risks = sorted(
        (m for m in metrics if m.bus_factor == 1 and m.churn_90d > 0),
        key=lambda m: m.churn_90d,
        reverse=True,
    )[:10]
    ai_hotspots = sorted(
        (m for m in metrics if m.ai_share >= 0.5),
        key=lambda m: m.churn_90d,
        reverse=True,
    )[:10]

    # Contributor leaderboard: total ownership weighted by file change volume.
    weight_by_file = {m.file_id: max(m.total_changes, 1) for m in metrics}
    contrib_weight: dict[int, float] = defaultdict(float)
    for o in db.query(OwnershipScore).filter(OwnershipScore.repo_id == repo_id):
        contrib_weight[o.contributor_id] += o.score * weight_by_file.get(o.file_id, 1)
    commit_counts = dict(
        db.query(Commit.contributor_id, func.count(Commit.id))
        .filter(Commit.repo_id == repo_id)
        .group_by(Commit.contributor_id)
        .all()
    )
    total_weight = sum(contrib_weight.values()) or 1.0
    top_ids = sorted(contrib_weight, key=contrib_weight.get, reverse=True)[:15]
    contributors = {
        c.id: c for c in db.query(Contributor).filter(Contributor.id.in_(top_ids))
    } if top_ids else {}
    leaderboard = [
        {
            "login": contributors[cid].login,
            "name": contributors[cid].name,
            "avatar_url": contributors[cid].avatar_url,
            "is_bot": contributors[cid].is_bot,
            "is_ai": contributors[cid].is_ai,
            "knowledge_share": round(contrib_weight[cid] / total_weight, 3),
            "commits": commit_counts.get(cid, 0),
        }
        for cid in top_ids
        if cid in contributors
    ]

    total_changes = sum(m.total_changes for m in metrics) or 1
    ai_overall = sum(m.ai_share * m.total_changes for m in metrics) / total_changes
    bus1_count = sum(1 for m in metrics if m.bus_factor == 1)

    n_commits = db.query(func.count(Commit.id)).filter(Commit.repo_id == repo_id).scalar()
    n_prs = db.query(func.count(PullRequest.id)).filter(PullRequest.repo_id == repo_id).scalar()
    open_prs = (
        db.query(func.count(PullRequest.id))
        .filter(PullRequest.repo_id == repo_id, PullRequest.state == "open")
        .scalar()
    )

    return {
        "summary": {
            "files": len(files),
            "loc": sum(f.loc or 0 for f in files.values()),
            "commits": n_commits,
            "pull_requests": n_prs,
            "open_prs": open_prs,
            "contributors": len(contrib_weight),
            "ai_share": round(ai_overall, 3),
            "bus_factor_1_files": bus1_count,
        },
        "hotspots": [file_row(m) for m in hotspots],
        "knowledge_risks": [file_row(m) for m in knowledge_risks],
        "ai_hotspots": [file_row(m) for m in ai_hotspots],
        "contributors": leaderboard,
    }
