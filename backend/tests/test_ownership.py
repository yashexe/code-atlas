from app.models import OwnershipScore
from app.services.ownership import blend, compute_repo_ownership, decay

from .factories import NOW, make_commit, make_contributor, make_file, make_pr, make_repo, make_review


def test_decay_half_life():
    assert decay(0) == 1.0
    assert abs(decay(90) - 0.5) < 1e-9
    assert decay(900) < 0.01


def test_blend_normalizes_to_one():
    result = blend({
        1: {"recency": 3.0, "proportion": 300.0},
        2: {"recency": 1.0, "proportion": 100.0},
    })
    total = sum(r["score"] for r in result.values())
    assert abs(total - 1.0) < 1e-9
    assert abs(result[1]["score"] - 0.75) < 1e-9
    assert abs(result[2]["score"] - 0.25) < 1e-9


def test_blend_renormalizes_missing_components():
    # only recency present: weight redistributes fully onto it
    result = blend({1: {"recency": 2.0}, 2: {"recency": 2.0}})
    assert abs(result[1]["score"] - 0.5) < 1e-9


def test_blend_review_participation_counts():
    base = blend({1: {"recency": 1.0, "proportion": 100.0},
                  2: {"recency": 1.0, "proportion": 100.0}})
    with_reviews = blend({1: {"recency": 1.0, "proportion": 100.0},
                          2: {"recency": 1.0, "proportion": 100.0, "reviews": 5.0}})
    assert with_reviews[2]["score"] > base[2]["score"]
    assert with_reviews[2]["score"] > with_reviews[1]["score"]


def test_blend_empty():
    assert blend({}) == {}


def test_compute_repo_ownership_end_to_end(db):
    repo = make_repo(db)
    alice = make_contributor(db, repo, "alice")
    bob = make_contributor(db, repo, "bob")
    f = make_file(db, repo, "src/core.py")

    # alice: recent commit; bob: same volume but over a year ago
    make_commit(db, repo, alice, [f], days_ago=2, adds=80, dels=20)
    make_commit(db, repo, bob, [f], days_ago=400, adds=80, dels=20)
    # bob authored the merged PR; alice reviewed it
    pr = make_pr(db, repo, bob, [f])
    make_review(db, pr, alice)

    n = compute_repo_ownership(db, repo.id, now=NOW)
    assert n == 2
    scores = {
        s.contributor_id: s
        for s in db.query(OwnershipScore).filter(OwnershipScore.file_id == f.id)
    }
    total = sum(s.score for s in scores.values())
    assert abs(total - 1.0) < 1e-6
    # recency dominates: alice should lead despite bob's PR authorship
    assert scores[alice.id].score > scores[bob.id].score
    assert scores[alice.id].components["reviews"] == 1.0
    assert scores[bob.id].components["prs"] == 1.0


def test_ownership_recomputation_is_idempotent(db):
    repo = make_repo(db)
    alice = make_contributor(db, repo, "alice")
    f = make_file(db, repo, "a.py")
    make_commit(db, repo, alice, [f], days_ago=1)

    compute_repo_ownership(db, repo.id, now=NOW)
    compute_repo_ownership(db, repo.id, now=NOW)
    rows = db.query(OwnershipScore).filter(OwnershipScore.repo_id == repo.id).all()
    assert len(rows) == 1
    assert abs(rows[0].score - 1.0) < 1e-9
