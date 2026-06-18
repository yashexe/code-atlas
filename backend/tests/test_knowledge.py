from app.models import FileMetrics
from app.services.knowledge import bus_factor, compute_file_metrics, hhi
from app.services.ownership import compute_repo_ownership

from .factories import NOW, make_commit, make_contributor, make_file, make_repo


def test_hhi():
    assert hhi([1.0]) == 1.0
    assert abs(hhi([0.5, 0.5]) - 0.5) < 1e-9
    assert abs(hhi([0.25] * 4) - 0.25) < 1e-9
    assert hhi([]) == 0.0


def test_bus_factor():
    assert bus_factor([1.0]) == 1
    assert bus_factor([0.4, 0.3, 0.3]) == 2
    assert bus_factor([0.6, 0.4]) == 1
    assert bus_factor([]) == 0


def test_compute_file_metrics(db):
    repo = make_repo(db)
    alice = make_contributor(db, repo, "alice")
    claude = make_contributor(db, repo, "claude-bot", is_ai=True)
    f = make_file(db, repo, "src/api.py")

    make_commit(db, repo, alice, [f], days_ago=5, adds=100, dels=0)
    make_commit(db, repo, claude, [f], days_ago=2, adds=100, dels=0, is_ai=True)
    make_commit(db, repo, alice, [f], days_ago=200, adds=50, dels=50)

    compute_repo_ownership(db, repo.id, now=NOW)
    n = compute_file_metrics(db, repo.id, now=NOW)
    assert n == 1

    m = db.get(FileMetrics, f.id)
    assert m.total_commits == 3
    assert m.total_changes == 300
    assert m.churn_30d == 200          # the two recent commits
    assert m.churn_90d == 200
    assert 0.0 < m.ai_share < 1.0      # one of two recent commits is AI
    assert m.ai_share > 0.4            # AI commit is most recent → weighted up
    assert m.bus_factor >= 1
    assert m.top_owner_id == alice.id
