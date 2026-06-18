"""Reviewer recommendation: rank contributors by their ownership of exactly the
files being changed, weighted by how heavily each file is changed, with a boost
for recent review activity in those files. Bots/AI identities are excluded."""
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..models import Contributor, File, OwnershipScore, PRFile, Review
from .ownership import age_days

REVIEW_BOOST = 0.15  # max additive boost from recent review activity
REVIEW_RECENCY_DAYS = 180


def recommend_reviewers(
    db: Session,
    repo_id: int,
    path_weights: dict[str, float],
    exclude_contributor_id: int | None = None,
    limit: int = 5,
) -> list[dict]:
    files = (
        db.query(File)
        .filter(File.repo_id == repo_id, File.path.in_(list(path_weights.keys())))
        .all()
    )
    if not files:
        return []
    fid_weight = {f.id: max(path_weights.get(f.path, 1.0), 1.0) for f in files}
    fid_path = {f.id: f.path for f in files}
    total_weight = sum(fid_weight.values())

    scores: dict[int, float] = defaultdict(float)
    reasons: dict[int, list] = defaultdict(list)
    for row in (
        db.query(OwnershipScore)
        .filter(OwnershipScore.repo_id == repo_id, OwnershipScore.file_id.in_(fid_weight))
    ):
        w = fid_weight[row.file_id] / total_weight
        scores[row.contributor_id] += row.score * w
        reasons[row.contributor_id].append((fid_path[row.file_id], row.score))

    # Boost for recent reviews on PRs touching these files.
    now = datetime.now(timezone.utc)
    review_counts: dict[int, float] = defaultdict(float)
    rows = (
        db.query(Review.reviewer_contributor_id, Review.submitted_at)
        .join(PRFile, PRFile.pr_id == Review.pr_id)
        .filter(PRFile.file_id.in_(fid_weight))
        .all()
    )
    for cid, submitted_at in rows:
        if age_days(now, submitted_at) <= REVIEW_RECENCY_DAYS:
            review_counts[cid] += 1
    max_reviews = max(review_counts.values(), default=0)
    if max_reviews > 0:
        for cid, n in review_counts.items():
            scores[cid] += REVIEW_BOOST * (n / max_reviews)

    if exclude_contributor_id is not None:
        scores.pop(exclude_contributor_id, None)

    contributors = {
        c.id: c
        for c in db.query(Contributor).filter(Contributor.id.in_(list(scores.keys())))
    }
    ranked = sorted(scores.items(), key=lambda t: t[1], reverse=True)
    top_score = ranked[0][1] if ranked else 1.0

    out = []
    for cid, score in ranked:
        c = contributors.get(cid)
        if c is None or c.is_bot or c.is_ai:
            continue
        top_files = sorted(reasons.get(cid, []), key=lambda t: t[1], reverse=True)[:3]
        out.append(
            {
                "contributor_id": cid,
                "login": c.login,
                "name": c.name,
                "avatar_url": c.avatar_url,
                "score": round(score / top_score, 3) if top_score > 0 else 0.0,
                "recent_reviews": int(review_counts.get(cid, 0)),
                "reasons": [
                    {"path": p, "ownership": round(s, 3)} for p, s in top_files
                ],
            }
        )
        if len(out) >= limit:
            break
    return out
