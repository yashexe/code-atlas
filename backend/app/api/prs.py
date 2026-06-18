from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..db import get_db
from ..models import Contributor, PRFile, PullRequest, Review, User
from ..services.reviewers import recommend_reviewers

router = APIRouter()


def _author(db: Session, pr: PullRequest) -> dict | None:
    if pr.author_contributor_id is None:
        return None
    c = db.get(Contributor, pr.author_contributor_id)
    if not c:
        return None
    return {"login": c.login, "name": c.name, "avatar_url": c.avatar_url}


@router.get("/{repo_id}/prs")
def list_prs(
    repo_id: int,
    state: str = "all",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list:
    q = db.query(PullRequest).filter(PullRequest.repo_id == repo_id)
    if state != "all":
        q = q.filter(PullRequest.state == state)
    prs = q.order_by(PullRequest.number.desc()).limit(200).all()
    return [
        {
            "number": pr.number,
            "title": pr.title,
            "state": pr.state,
            "author": _author(db, pr),
            "created_at": pr.created_at.isoformat() if pr.created_at else None,
            "merged_at": pr.merged_at.isoformat() if pr.merged_at else None,
            "additions": pr.additions,
            "deletions": pr.deletions,
            "changed_files": pr.changed_files,
            "risk_score": pr.risk_score,
        }
        for pr in prs
    ]


@router.get("/{repo_id}/prs/{number}")
def pr_detail(
    repo_id: int,
    number: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    pr = (
        db.query(PullRequest)
        .filter(PullRequest.repo_id == repo_id, PullRequest.number == number)
        .first()
    )
    if not pr:
        raise HTTPException(404, "pull request not found")

    files = db.query(PRFile).filter(PRFile.pr_id == pr.id).all()
    path_weights = {
        pf.path: float((pf.additions or 0) + (pf.deletions or 0)) for pf in files
    }
    recommendations = recommend_reviewers(
        db,
        repo_id,
        path_weights or {},
        exclude_contributor_id=pr.author_contributor_id,
        limit=5,
    )

    reviews = (
        db.query(Review, Contributor)
        .join(Contributor, Review.reviewer_contributor_id == Contributor.id)
        .filter(Review.pr_id == pr.id)
        .all()
    )

    return {
        "number": pr.number,
        "title": pr.title,
        "state": pr.state,
        "author": _author(db, pr),
        "created_at": pr.created_at.isoformat() if pr.created_at else None,
        "merged_at": pr.merged_at.isoformat() if pr.merged_at else None,
        "additions": pr.additions,
        "deletions": pr.deletions,
        "changed_files": pr.changed_files,
        "risk_score": pr.risk_score,
        "risk_factors": pr.risk_factors or {},
        "files": [
            {"path": pf.path, "additions": pf.additions, "deletions": pf.deletions}
            for pf in files
        ],
        "reviews": [
            {
                "reviewer": c.login or c.name,
                "state": r.state,
                "submitted_at": r.submitted_at.isoformat() if r.submitted_at else None,
            }
            for r, c in reviews
        ],
        "recommended_reviewers": recommendations,
    }
