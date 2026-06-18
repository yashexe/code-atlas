"""Knowledge-concentration metrics derived from ownership scores and history:
Herfindahl concentration, bus factor, AI share, churn."""
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..models import Commit, CommitFile, File, FileMetrics, OwnershipScore
from .ownership import age_days, decay


def hhi(shares: list[float]) -> float:
    """Herfindahl–Hirschman index over ownership shares (renormalized)."""
    total = sum(shares)
    if total <= 0:
        return 0.0
    return sum((s / total) ** 2 for s in shares)


def bus_factor(shares: list[float], threshold: float = 0.5) -> int:
    """Smallest number of top owners holding >= threshold of total ownership."""
    total = sum(shares)
    if total <= 0:
        return 0
    acc, n = 0.0, 0
    for s in sorted(shares, reverse=True):
        acc += s / total
        n += 1
        if acc >= threshold:
            return n
    return n


def compute_file_metrics(db: Session, repo_id: int, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)

    file_ids = {
        f.id for f in db.query(File.id).filter(File.repo_id == repo_id, File.is_deleted == False)  # noqa: E712
    }

    ownership: dict[int, list[tuple[int, float]]] = defaultdict(list)
    for row in db.query(OwnershipScore).filter(OwnershipScore.repo_id == repo_id):
        ownership[row.file_id].append((row.contributor_id, row.score))

    stats: dict[int, dict] = defaultdict(
        lambda: {
            "churn_30d": 0, "churn_90d": 0, "total_commits": 0, "total_changes": 0,
            "ai_weighted": 0.0, "all_weighted": 0.0, "last_modified": None,
        }
    )
    rows = (
        db.query(
            CommitFile.file_id,
            Commit.authored_at,
            CommitFile.additions,
            CommitFile.deletions,
            Commit.is_ai,
        )
        .join(Commit, CommitFile.commit_id == Commit.id)
        .filter(Commit.repo_id == repo_id)
        .all()
    )
    for fid, authored_at, adds, dels, is_ai in rows:
        if fid not in file_ids:
            continue
        s = stats[fid]
        changes = (adds or 0) + (dels or 0)
        age = age_days(now, authored_at)
        s["total_commits"] += 1
        s["total_changes"] += changes
        if age <= 30:
            s["churn_30d"] += changes
        if age <= 90:
            s["churn_90d"] += changes
        # AI share: recency-weighted so the metric reflects who maintains the
        # file *now*, not who generated its first draft years ago.
        w = decay(age) * max(changes, 1)
        s["all_weighted"] += w
        if is_ai:
            s["ai_weighted"] += w
        if s["last_modified"] is None or (authored_at and authored_at > s["last_modified"]):
            s["last_modified"] = authored_at

    db.query(FileMetrics).filter(FileMetrics.repo_id == repo_id).delete()
    count = 0
    for fid in file_ids:
        owners = ownership.get(fid, [])
        shares = [s for _, s in owners]
        top_owner_id, top_share = (None, 0.0)
        if owners:
            top_owner_id, top_share = max(owners, key=lambda t: t[1])
        s = stats.get(fid, {})
        all_w = s.get("all_weighted", 0.0)
        db.add(
            FileMetrics(
                file_id=fid,
                repo_id=repo_id,
                bus_factor=bus_factor(shares),
                hhi=hhi(shares),
                ai_share=(s.get("ai_weighted", 0.0) / all_w) if all_w > 0 else 0.0,
                churn_30d=s.get("churn_30d", 0),
                churn_90d=s.get("churn_90d", 0),
                total_commits=s.get("total_commits", 0),
                total_changes=s.get("total_changes", 0),
                top_owner_id=top_owner_id,
                top_owner_share=top_share,
                last_modified_at=s.get("last_modified"),
            )
        )
        count += 1
    db.commit()
    return count
