from app.models import Job
from app.services.knowledge import compute_file_metrics
from app.services.ownership import compute_repo_ownership
from app.services.risk import compute_pr_risk
from app.models import Dependency

from .factories import (
    make_commit,
    make_contributor,
    make_file,
    make_pr,
    make_repo,
    make_review,
)


def seed_repo(db):
    repo = make_repo(db)
    alice = make_contributor(db, repo, "alice")
    bob = make_contributor(db, repo, "bob")
    fa = make_file(db, repo, "src/core/engine.py")
    fb = make_file(db, repo, "src/core/util.py")
    fc = make_file(db, repo, "lib/legacy.py")
    make_commit(db, repo, alice, [fa, fb], days_ago=2, adds=100, dels=10)
    make_commit(db, repo, bob, [fc], days_ago=5, adds=60, dels=5)
    db.add(Dependency(repo_id=repo.id, src_file_id=fa.id, dst_file_id=fb.id, target="src.core.util"))
    db.add(Dependency(repo_id=repo.id, src_file_id=fa.id, dst_file_id=fc.id, target="lib.legacy"))
    db.commit()
    pr = make_pr(db, repo, bob, [fa], number=7, merged=False)
    make_review(db, pr, alice)
    compute_repo_ownership(db, repo.id)
    compute_file_metrics(db, repo.id)
    compute_pr_risk(db, repo.id)
    return repo, alice, bob


def test_me_dev_mode(client):
    resp = client.get("/api/auth/me")
    assert resp.status_code == 200
    assert resp.json()["login"] == "dev"


def test_add_repo_enqueues_job(client, db):
    resp = client.post("/api/repos", json={"full_name": "https://github.com/acme/rockets"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["full_name"] == "acme/rockets"
    assert body["status"] == "pending"
    job = db.query(Job).filter(Job.repo_id == body["id"]).first()
    assert job is not None and job.status == "queued"

    # idempotent
    again = client.post("/api/repos", json={"full_name": "acme/rockets"})
    assert again.json()["id"] == body["id"]


def test_add_repo_rejects_garbage(client):
    assert client.post("/api/repos", json={"full_name": "not a repo"}).status_code == 422


def test_graph_root_aggregates_modules(client, db):
    repo, *_ = seed_repo(db)
    resp = client.get(f"/api/repos/{repo.id}/graph")
    assert resp.status_code == 200
    body = resp.json()
    ids = {n["id"] for n in body["nodes"]}
    assert ids == {"m:src", "m:lib"}
    src = next(n for n in body["nodes"] if n["id"] == "m:src")
    assert src["files"] == 2
    assert src["top_owner"]["login"] == "alice"
    # file-level dep engine.py -> legacy.py aggregates to module edge src -> lib
    assert {"source": "m:src", "target": "m:lib", "weight": 1} in body["edges"]


def test_graph_zoom_to_files(client, db):
    repo, *_ = seed_repo(db)
    resp = client.get(f"/api/repos/{repo.id}/graph", params={"prefix": "src/core"})
    body = resp.json()
    ids = {n["id"] for n in body["nodes"]}
    assert "f:src/core/engine.py" in ids
    assert "f:src/core/util.py" in ids
    assert "m:lib" in ids  # out-of-scope context node
    lib = next(n for n in body["nodes"] if n["id"] == "m:lib")
    assert lib["context"] is True
    assert body["breadcrumbs"] == [
        {"label": "src", "prefix": "src"},
        {"label": "core", "prefix": "src/core"},
    ]


def test_file_node_detail(client, db):
    repo, alice, _ = seed_repo(db)
    resp = client.get(f"/api/repos/{repo.id}/node", params={"path": "src/core/engine.py"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["kind"] == "file"
    assert body["owners"][0]["login"] == "alice"
    assert "src/core/util.py" in body["imports"]
    assert body["metrics"]["total_commits"] == 1


def test_module_node_detail(client, db):
    repo, *_ = seed_repo(db)
    resp = client.get(f"/api/repos/{repo.id}/node", params={"path": "src/core"})
    body = resp.json()
    assert body["kind"] == "module"
    assert body["files"] == 2
    assert len(body["owners"]) >= 1


def test_pr_list_and_detail_with_recommendations(client, db):
    repo, alice, bob = seed_repo(db)
    listing = client.get(f"/api/repos/{repo.id}/prs").json()
    assert len(listing) == 1
    assert listing[0]["risk_score"] is not None

    detail = client.get(f"/api/repos/{repo.id}/prs/7").json()
    assert detail["author"]["login"] == "bob"
    assert set(detail["risk_factors"]) >= {"size", "unfamiliarity", "ai_share"}
    recs = detail["recommended_reviewers"]
    assert recs, "expected reviewer recommendations"
    assert recs[0]["login"] == "alice"  # owner of the touched file, not the author


def test_insights(client, db):
    repo, *_ = seed_repo(db)
    body = client.get(f"/api/repos/{repo.id}/insights").json()
    assert body["summary"]["files"] == 3
    assert body["summary"]["contributors"] == 2
    assert len(body["contributors"]) == 2
    assert body["contributors"][0]["knowledge_share"] >= body["contributors"][1]["knowledge_share"]


def test_file_search(client, db):
    repo, *_ = seed_repo(db)
    hits = client.get(f"/api/repos/{repo.id}/files", params={"q": "engine"}).json()
    assert [h["path"] for h in hits] == ["src/core/engine.py"]
