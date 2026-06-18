import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..db import get_db
from ..models import File, Job, Repository, User

router = APIRouter()

FULL_NAME_RE = re.compile(r"^[\w.-]+/[\w.-]+$")


class AddRepo(BaseModel):
    full_name: str


def serialize_repo(db: Session, repo: Repository) -> dict:
    job = (
        db.query(Job)
        .filter(Job.repo_id == repo.id)
        .order_by(Job.id.desc())
        .first()
    )
    return {
        "id": repo.id,
        "full_name": repo.full_name,
        "owner": repo.owner,
        "name": repo.name,
        "default_branch": repo.default_branch,
        "head_sha": repo.head_sha,
        "status": repo.status,
        "error": repo.error,
        "notes": repo.notes or {},
        "last_ingested_at": repo.last_ingested_at.isoformat() if repo.last_ingested_at else None,
        "job": {
            "id": job.id,
            "type": job.type,
            "status": job.status,
            "progress": job.progress,
            "message": job.message,
        }
        if job
        else None,
    }


@router.get("")
def list_repos(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list:
    repos = db.query(Repository).order_by(Repository.created_at.desc()).all()
    return [serialize_repo(db, r) for r in repos]


@router.post("")
def add_repo(
    body: AddRepo, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    full_name = body.full_name.strip().strip("/")
    # accept a pasted GitHub URL too
    m = re.search(r"github\.com[/:]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", full_name)
    if m:
        full_name = m.group(1)
    if not FULL_NAME_RE.match(full_name):
        raise HTTPException(422, "expected owner/name or a GitHub URL")
    existing = db.query(Repository).filter(Repository.full_name == full_name).first()
    if existing:
        return serialize_repo(db, existing)
    owner, name = full_name.split("/", 1)
    repo = Repository(owner=owner, name=name, full_name=full_name)
    db.add(repo)
    db.flush()
    db.add(Job(repo_id=repo.id, type="ingest"))
    db.commit()
    return serialize_repo(db, repo)


@router.get("/{repo_id}")
def get_repo(
    repo_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(404, "repository not found")
    return serialize_repo(db, repo)


@router.post("/{repo_id}/refresh")
def refresh_repo(
    repo_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(404, "repository not found")
    pending = (
        db.query(Job)
        .filter(Job.repo_id == repo.id, Job.status.in_(["queued", "running"]))
        .first()
    )
    if not pending:
        db.add(Job(repo_id=repo.id, type="refresh"))
        db.commit()
    return serialize_repo(db, repo)


@router.delete("/{repo_id}")
def delete_repo(
    repo_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    repo = db.get(Repository, repo_id)
    if not repo:
        raise HTTPException(404, "repository not found")
    db.delete(repo)
    db.commit()
    return {"ok": True}


@router.get("/{repo_id}/files")
def search_files(
    repo_id: int,
    q: str = "",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list:
    query = db.query(File).filter(File.repo_id == repo_id, File.is_deleted == False)  # noqa: E712
    if q:
        query = query.filter(File.path.ilike(f"%{q}%"))
    return [
        {"id": f.id, "path": f.path, "language": f.language, "loc": f.loc}
        for f in query.order_by(File.path).limit(50)
    ]
