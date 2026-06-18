"""The map API. Semantic zoom over the directory hierarchy: at any prefix the
visible nodes are its immediate children (subdirectories as module nodes, files
as leaves); the rest of the repo collapses into dimmed top-level context nodes.
File-level dependency edges are aggregated onto whatever nodes are visible."""
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..db import get_db
from ..models import (
    Commit,
    CommitFile,
    Contributor,
    Dependency,
    File,
    FileMetrics,
    OwnershipScore,
    Repository,
    Symbol,
    User,
)

router = APIRouter()


def _bucket_for(path: str, prefix: str) -> tuple[str, str]:
    """Return (bucket_id, kind). Buckets: 'f:<path>' file, 'm:<dirpath>' module."""
    if prefix:
        if not path.startswith(prefix + "/"):
            if "/" in path:
                return f"m:{path.split('/', 1)[0]}", "context"
            return f"f:{path}", "context"  # root-level file outside the prefix
        rest = path[len(prefix) + 1 :]
    else:
        rest = path
    if "/" in rest:
        seg = rest.split("/", 1)[0]
        base = f"{prefix}/{seg}" if prefix else seg
        return f"m:{base}", "module"
    return f"f:{path}", "file"


def _contributor_brief(c: Contributor | None) -> dict | None:
    if c is None:
        return None
    return {
        "id": c.id,
        "login": c.login,
        "name": c.name,
        "avatar_url": c.avatar_url,
        "is_bot": c.is_bot,
        "is_ai": c.is_ai,
    }


@router.get("/{repo_id}/graph")
def get_graph(
    repo_id: int,
    prefix: str = "",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(404, "repository not found")
    prefix = prefix.strip("/")

    files = (
        db.query(File)
        .filter(File.repo_id == repo_id, File.is_deleted == False)  # noqa: E712
        .all()
    )
    metrics = {m.file_id: m for m in db.query(FileMetrics).filter(FileMetrics.repo_id == repo_id)}

    file_bucket: dict[int, str] = {}
    buckets: dict[str, dict] = {}
    for f in files:
        bucket_id, kind = _bucket_for(f.path, prefix)
        file_bucket[f.id] = bucket_id
        b = buckets.get(bucket_id)
        if b is None:
            path = bucket_id[2:]
            b = buckets[bucket_id] = {
                "id": bucket_id,
                "kind": "file" if bucket_id.startswith("f:") else "module",
                "context": kind == "context",
                "path": path,
                "label": path.rsplit("/", 1)[-1],
                "language": None,
                "files": 0,
                "loc": 0,
                "commits": 0,
                "churn_30d": 0,
                "churn_90d": 0,
                "_hhi_w": 0.0,
                "_ai_w": 0.0,
                "_w": 0.0,
                "bus_factor": None,
                "last_modified_at": None,
            }
        m = metrics.get(f.id)
        b["files"] += 1
        b["loc"] += f.loc or 0
        if bucket_id.startswith("f:"):
            b["language"] = f.language
        if m:
            w = max(m.total_changes, 1)
            b["commits"] += m.total_commits
            b["churn_30d"] += m.churn_30d
            b["churn_90d"] += m.churn_90d
            b["_hhi_w"] += m.hhi * w
            b["_ai_w"] += m.ai_share * w
            b["_w"] += w
            if m.bus_factor > 0:
                b["bus_factor"] = (
                    m.bus_factor if b["bus_factor"] is None else min(b["bus_factor"], m.bus_factor)
                )
            if m.last_modified_at and (
                b["last_modified_at"] is None or m.last_modified_at > b["last_modified_at"]
            ):
                b["last_modified_at"] = m.last_modified_at

    # Dominant owner per bucket: ownership weighted by each file's change volume.
    owner_weight: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    for row in db.query(OwnershipScore).filter(OwnershipScore.repo_id == repo_id):
        bucket_id = file_bucket.get(row.file_id)
        if bucket_id is None:
            continue
        m = metrics.get(row.file_id)
        w = max(m.total_changes, 1) if m else 1
        owner_weight[bucket_id][row.contributor_id] += row.score * w

    top_owner_ids = set()
    bucket_top_owner: dict[str, tuple[int, float]] = {}
    for bucket_id, weights in owner_weight.items():
        total = sum(weights.values())
        if total <= 0:
            continue
        cid, w = max(weights.items(), key=lambda t: t[1])
        bucket_top_owner[bucket_id] = (cid, w / total)
        top_owner_ids.add(cid)

    contributors = {
        c.id: c for c in db.query(Contributor).filter(Contributor.id.in_(top_owner_ids))
    } if top_owner_ids else {}

    nodes = []
    for bucket_id, b in buckets.items():
        w = b.pop("_w")
        hhi_w = b.pop("_hhi_w")
        ai_w = b.pop("_ai_w")
        b["hhi"] = round(hhi_w / w, 4) if w > 0 else 0.0
        b["ai_share"] = round(ai_w / w, 4) if w > 0 else 0.0
        b["bus_factor"] = b["bus_factor"] or 0
        b["last_modified_at"] = (
            b["last_modified_at"].isoformat() if b["last_modified_at"] else None
        )
        top = bucket_top_owner.get(bucket_id)
        b["top_owner"] = None
        if top:
            cid, share = top
            brief = _contributor_brief(contributors.get(cid))
            if brief:
                brief["share"] = round(share, 3)
                b["top_owner"] = brief
        nodes.append(b)

    edge_weight: dict[tuple[str, str], int] = defaultdict(int)
    for dep in db.query(Dependency).filter(
        Dependency.repo_id == repo_id, Dependency.dst_file_id != None  # noqa: E711
    ):
        src_b = file_bucket.get(dep.src_file_id)
        dst_b = file_bucket.get(dep.dst_file_id)
        if not src_b or not dst_b or src_b == dst_b:
            continue
        edge_weight[(src_b, dst_b)] += 1
    edges = [
        {"source": s, "target": t, "weight": w} for (s, t), w in edge_weight.items()
    ]

    crumbs = []
    acc = []
    for seg in prefix.split("/") if prefix else []:
        acc.append(seg)
        crumbs.append({"label": seg, "prefix": "/".join(acc)})

    return {
        "repo": {"id": repo.id, "full_name": repo.full_name, "status": repo.status},
        "prefix": prefix,
        "breadcrumbs": crumbs,
        "nodes": nodes,
        "edges": edges,
    }


@router.get("/{repo_id}/node")
def node_detail(
    repo_id: int,
    path: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """Detail for a map node: a file path, or a directory prefix (module)."""
    path = path.strip("/")
    f = (
        db.query(File)
        .filter(File.repo_id == repo_id, File.path == path, File.is_deleted == False)  # noqa: E712
        .first()
    )
    if f:
        return _file_detail(db, repo_id, f)
    return _module_detail(db, repo_id, path)


def _owners_payload(db: Session, rows: list[tuple[int, float, dict | None]], limit: int = 8) -> list:
    rows = sorted(rows, key=lambda t: t[1], reverse=True)[:limit]
    ids = [cid for cid, _, _ in rows]
    contributors = (
        {c.id: c for c in db.query(Contributor).filter(Contributor.id.in_(ids))} if ids else {}
    )
    out = []
    for cid, score, components in rows:
        brief = _contributor_brief(contributors.get(cid))
        if brief:
            brief["score"] = round(score, 3)
            brief["components"] = components
            out.append(brief)
    return out


def _recent_commits(db: Session, repo_id: int, file_ids: list[int], limit: int = 10) -> list:
    # DISTINCT must apply to commit ids, not full rows: Postgres json columns
    # (ai_signals) have no equality operator.
    touching = db.query(CommitFile.commit_id).filter(CommitFile.file_id.in_(file_ids)).distinct()
    rows = (
        db.query(Commit, Contributor)
        .join(Contributor, Commit.contributor_id == Contributor.id)
        .filter(Commit.repo_id == repo_id, Commit.id.in_(touching))
        .order_by(Commit.authored_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "sha": c.sha[:10],
            "message": (c.message or "").splitlines()[0][:120] if c.message else "",
            "author": contrib.login or contrib.name,
            "authored_at": c.authored_at.isoformat() if c.authored_at else None,
            "is_ai": c.is_ai,
        }
        for c, contrib in rows
    ]


def _file_detail(db: Session, repo_id: int, f: File) -> dict:
    m = db.get(FileMetrics, f.id)
    owners = [
        (o.contributor_id, o.score, o.components)
        for o in db.query(OwnershipScore).filter(OwnershipScore.file_id == f.id)
    ]
    symbols = [
        {"name": s.name, "kind": s.kind, "line": s.line}
        for s in db.query(Symbol).filter(Symbol.file_id == f.id).order_by(Symbol.line).limit(40)
    ]
    deps_out = (
        db.query(Dependency, File.path)
        .join(File, Dependency.dst_file_id == File.id)
        .filter(Dependency.src_file_id == f.id)
        .all()
    )
    deps_in = (
        db.query(Dependency, File.path)
        .join(File, Dependency.src_file_id == File.id)
        .filter(Dependency.dst_file_id == f.id)
        .all()
    )
    external = [
        d.target
        for d in db.query(Dependency).filter(
            Dependency.src_file_id == f.id, Dependency.external == True  # noqa: E712
        ).limit(30)
    ]
    return {
        "kind": "file",
        "path": f.path,
        "language": f.language,
        "loc": f.loc,
        "metrics": {
            "bus_factor": m.bus_factor if m else 0,
            "hhi": m.hhi if m else 0,
            "ai_share": m.ai_share if m else 0,
            "churn_30d": m.churn_30d if m else 0,
            "churn_90d": m.churn_90d if m else 0,
            "total_commits": m.total_commits if m else 0,
            "last_modified_at": m.last_modified_at.isoformat() if m and m.last_modified_at else None,
        },
        "owners": _owners_payload(db, owners),
        "symbols": symbols,
        "imports": sorted({p for _, p in deps_out}),
        "imported_by": sorted({p for _, p in deps_in}),
        "external_imports": external,
        "recent_commits": _recent_commits(db, repo_id, [f.id]),
    }


def _module_detail(db: Session, repo_id: int, prefix: str) -> dict:
    files = (
        db.query(File)
        .filter(
            File.repo_id == repo_id,
            File.is_deleted == False,  # noqa: E712
            File.path.like(f"{prefix}/%") if prefix else File.path.like("%"),
        )
        .all()
    )
    if not files:
        raise HTTPException(404, "no such file or module")
    fids = [f.id for f in files]
    metrics = {
        m.file_id: m
        for m in db.query(FileMetrics).filter(FileMetrics.file_id.in_(fids))
    }

    owner_weight: dict[int, float] = defaultdict(float)
    for o in db.query(OwnershipScore).filter(OwnershipScore.file_id.in_(fids)):
        m = metrics.get(o.file_id)
        w = max(m.total_changes, 1) if m else 1
        owner_weight[o.contributor_id] += o.score * w
    total_w = sum(owner_weight.values()) or 1.0
    owners = [(cid, w / total_w, None) for cid, w in owner_weight.items()]

    by_risk = sorted(
        files,
        key=lambda f: (metrics[f.id].hhi * (1 + metrics[f.id].churn_90d)) if f.id in metrics else 0,
        reverse=True,
    )[:8]
    bus1 = [f.path for f in files if f.id in metrics and metrics[f.id].bus_factor == 1]

    total_changes = sum(m.total_changes for m in metrics.values()) or 1
    ai_share = sum(m.ai_share * m.total_changes for m in metrics.values()) / total_changes

    return {
        "kind": "module",
        "path": prefix,
        "files": len(files),
        "loc": sum(f.loc or 0 for f in files),
        "metrics": {
            "ai_share": round(ai_share, 4),
            "bus_factor_1_files": len(bus1),
            "total_commits": sum(m.total_commits for m in metrics.values()),
            "churn_90d": sum(m.churn_90d for m in metrics.values()),
        },
        "owners": _owners_payload(db, owners),
        "knowledge_risks": bus1[:10],
        "hotspots": [
            {
                "path": f.path,
                "hhi": round(metrics[f.id].hhi, 3),
                "churn_90d": metrics[f.id].churn_90d,
                "bus_factor": metrics[f.id].bus_factor,
            }
            for f in by_risk
            if f.id in metrics
        ],
        "recent_commits": _recent_commits(db, repo_id, fids),
    }
