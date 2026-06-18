"""Ingestion worker: polls the jobs table, claims jobs atomically, runs the
pipeline. Safe to run multiple instances against Postgres (SKIP LOCKED claims).
Also enqueues periodic refresh jobs so the atlas stays current.

Usage: python -m app.ingest.worker
"""
import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from ..config import settings
from ..db import SessionLocal
from ..models import Job, Repository
from .pipeline import run_ingest

log = logging.getLogger("atlas.worker")
POLL_SECONDS = 3


def claim_next_job(db: Session) -> Job | None:
    q = db.query(Job).filter(Job.status == "queued").order_by(Job.id)
    if db.get_bind().dialect.name == "postgresql":
        q = q.with_for_update(skip_locked=True)
    job = q.first()
    if job is None:
        db.rollback()
        return None
    job.status = "running"
    job.started_at = datetime.now(timezone.utc)
    db.commit()
    return job


def schedule_refreshes(db: Session) -> None:
    if settings.refresh_interval_min <= 0:
        return
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=settings.refresh_interval_min)
    stale = (
        db.query(Repository)
        .filter(Repository.status == "ready", Repository.last_ingested_at < cutoff)
        .all()
    )
    for repo in stale:
        pending = (
            db.query(Job)
            .filter(Job.repo_id == repo.id, Job.status.in_(["queued", "running"]))
            .first()
        )
        if pending is None:
            db.add(Job(repo_id=repo.id, type="refresh"))
            log.info("scheduled refresh for %s", repo.full_name)
    db.commit()


def run_one(db: Session) -> bool:
    job = claim_next_job(db)
    if job is None:
        return False
    repo = db.get(Repository, job.repo_id)
    if repo is None:
        job.status = "error"
        job.error = "repository no longer exists"
        db.commit()
        return True
    log.info("job %s: %s %s", job.id, job.type, repo.full_name)
    try:
        run_ingest(db, repo, job)
        log.info("job %s done", job.id)
    except Exception as exc:
        log.exception("job %s failed: %s", job.id, exc)
    return True


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    log.info("worker started (refresh every %s min)", settings.refresh_interval_min)
    while True:
        db = SessionLocal()
        try:
            worked = run_one(db)
            schedule_refreshes(db)
        except Exception:
            log.exception("worker loop error")
            worked = False
        finally:
            db.close()
        if not worked:
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
