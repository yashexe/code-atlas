from app.models import PullRequest
from app.services.ownership import compute_repo_ownership
from app.services.knowledge import compute_file_metrics
from app.services.risk import RISK_WEIGHTS, compute_pr_risk, score_pr_risk

from .factories import make_commit, make_contributor, make_file, make_pr, make_repo


def test_score_bounds():
    low, _ = score_pr_risk(0, 0, 0.0, 0.0, 1.0, 0.0)
    high, _ = score_pr_risk(100000, 100, 1.0, 1.0, 0.0, 1.0)
    assert low == 0.0
    assert high == 100.0


def test_score_monotonic_in_size():
    small, _ = score_pr_risk(10, 1, 0.5, 0.0, 0.5, 0.0)
    big, _ = score_pr_risk(5000, 1, 0.5, 0.0, 0.5, 0.0)
    assert big > small


def test_unfamiliar_author_is_riskier():
    owner, _ = score_pr_risk(100, 2, 0.5, 0.0, 0.9, 0.0)
    stranger, _ = score_pr_risk(100, 2, 0.5, 0.0, 0.0, 0.0)
    assert stranger > owner


def test_factors_complete_and_weighted():
    _, factors = score_pr_risk(500, 5, 0.3, 0.2, 0.4, 0.1)
    assert set(factors) == set(RISK_WEIGHTS)
    assert all(0.0 <= v <= 1.0 for v in factors.values())
    assert abs(sum(RISK_WEIGHTS.values()) - 1.0) < 1e-9


def test_compute_pr_risk_end_to_end(db):
    repo = make_repo(db)
    alice = make_contributor(db, repo, "alice")
    outsider = make_contributor(db, repo, "newbie")
    f = make_file(db, repo, "src/core.py")
    make_commit(db, repo, alice, [f], days_ago=3, adds=200, dels=50)

    pr_owner = make_pr(db, repo, alice, [f], number=1, merged=False)
    pr_outsider = make_pr(db, repo, outsider, [f], number=2, merged=False)

    compute_repo_ownership(db, repo.id)
    compute_file_metrics(db, repo.id)
    n = compute_pr_risk(db, repo.id)
    assert n == 2

    prs = {p.number: p for p in db.query(PullRequest).filter(PullRequest.repo_id == repo.id)}
    assert prs[1].risk_score is not None
    assert prs[2].risk_score > prs[1].risk_score  # outsider editing alice's file
    assert "unfamiliarity" in prs[2].risk_factors
