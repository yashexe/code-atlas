"""Pull-request risk scoring (0–100) with an explainable factor breakdown."""
import math
from collections import defaultdict

from sqlalchemy.orm import Session

from ..models import FileMetrics, OwnershipScore, PRFile, PullRequest

RISK_WEIGHTS = {
    "size": 0.20,          # log-scaled lines changed
    "breadth": 0.10,       # files touched
    "concentration": 0.20, # avg HHI of touched files
    "bus_factor_1": 0.15,  # fraction of touched files with bus factor <= 1
    "unfamiliarity": 0.20, # 1 - author's ownership of touched files
    "ai_share": 0.15,      # avg AI share of touched files
}

SIZE_SATURATION_LINES = 2000
BREADTH_SATURATION_FILES = 30


def score_pr_risk(
    lines_changed: int,
    files_touched: int,
    avg_hhi: float,
    bus1_fraction: float,
    author_ownership: float,
    avg_ai_share: float,
) -> tuple[float, dict]:
    factors = {
        "size": min(1.0, math.log10(1 + max(lines_changed, 0)) / math.log10(1 + SIZE_SATURATION_LINES)),
        "breadth": min(1.0, files_touched / BREADTH_SATURATION_FILES),
        "concentration": max(0.0, min(1.0, avg_hhi)),
        "bus_factor_1": max(0.0, min(1.0, bus1_fraction)),
        "unfamiliarity": max(0.0, min(1.0, 1.0 - author_ownership)),
        "ai_share": max(0.0, min(1.0, avg_ai_share)),
    }
    score = 100.0 * sum(RISK_WEIGHTS[k] * factors[k] for k in RISK_WEIGHTS)
    return round(score, 1), {k: round(v, 3) for k, v in factors.items()}


def compute_pr_risk(db: Session, repo_id: int) -> int:
    """Recompute risk for every PR in the repo against current metrics."""
    metrics = {m.file_id: m for m in db.query(FileMetrics).filter(FileMetrics.repo_id == repo_id)}

    ownership: dict[tuple[int, int], float] = {}
    for row in db.query(OwnershipScore).filter(OwnershipScore.repo_id == repo_id):
        ownership[(row.file_id, row.contributor_id)] = row.score

    pr_files: dict[int, list[PRFile]] = defaultdict(list)
    for pf in (
        db.query(PRFile)
        .join(PullRequest, PRFile.pr_id == PullRequest.id)
        .filter(PullRequest.repo_id == repo_id)
    ):
        pr_files[pf.pr_id].append(pf)

    count = 0
    for pr in db.query(PullRequest).filter(PullRequest.repo_id == repo_id):
        touched = pr_files.get(pr.id, [])
        known = [pf for pf in touched if pf.file_id is not None and pf.file_id in metrics]

        lines = pr.additions + pr.deletions
        if known:
            weights = [max((pf.additions or 0) + (pf.deletions or 0), 1) for pf in known]
            wsum = sum(weights)
            avg_hhi = sum(metrics[pf.file_id].hhi * w for pf, w in zip(known, weights)) / wsum
            avg_ai = sum(metrics[pf.file_id].ai_share * w for pf, w in zip(known, weights)) / wsum
            bus1 = sum(1 for pf in known if metrics[pf.file_id].bus_factor <= 1) / len(known)
            author_own = 0.0
            if pr.author_contributor_id is not None:
                author_own = (
                    sum(
                        ownership.get((pf.file_id, pr.author_contributor_id), 0.0) * w
                        for pf, w in zip(known, weights)
                    )
                    / wsum
                )
        else:
            avg_hhi = avg_ai = bus1 = author_own = 0.0

        pr.risk_score, pr.risk_factors = score_pr_risk(
            lines_changed=lines,
            files_touched=pr.changed_files or len(touched),
            avg_hhi=avg_hhi,
            bus1_fraction=bus1,
            author_ownership=author_own,
            avg_ai_share=avg_ai,
        )
        count += 1
    db.commit()
    return count
