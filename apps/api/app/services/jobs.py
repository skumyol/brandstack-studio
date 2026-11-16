"""Durable background execution on top of the `jobs` table.

Guarantees:
- Jobs survive restarts (state is in the DB; stale `running` jobs are reclaimed).
- Idempotent enqueue (`idempotency_key`) deduplicates retries and double events.
- Retry with exponential backoff, then `dead` (dead-letter) after max_attempts.
- Per-project concurrency of one: no two workers touch a project at once.
- Execution timeout, cancellation, supersession of queued work.
- Results are persisted *before* the completion event is emitted.
- A StaleRevision from a handler retries promptly against fresh state.
"""
from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Job, ProjectEvent, User
from app.services import event_bus
from app.services.knowledge import StaleRevision, current_revision

log = logging.getLogger("brandstack")

# Typed triggers. Only these kinds may be enqueued.
KINDS = {
    "memory.curate", "source.process", "source.reprocess", "research.run",
    "critique.run", "artifact.impact_scan", "artifact.generate", "embeddings.reindex",
}

# Replaced in tests; must return a Session (callers close it in production).
SessionFactory: Callable[[], Session] | None = None


def _session() -> Session:
    if SessionFactory is not None:
        return SessionFactory()
    from app.db.session import SessionLocal
    return SessionLocal()


@dataclass
class JobContext:
    db: Session
    job: Job
    user: User | None
    payload: dict[str, Any]


Handler = Callable[[JobContext], Awaitable[dict[str, Any]]]
HANDLERS: dict[str, Handler] = {}


def handler(kind: str):
    def deco(fn: Handler) -> Handler:
        HANDLERS[kind] = fn
        return fn
    return deco


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def enqueue(
    db: Session, project_id: int, kind: str, payload: dict[str, Any] | None = None, *,
    user_id: int | None = None, key: str | None = None, max_attempts: int = 3,
    timeout_sec: int = 120, supersede_queued: bool = False, delay_sec: float = 0,
) -> Job | None:
    """Queue a job. Returns the existing job on a duplicate key; None when the
    per-project hourly budget is exhausted."""
    if kind not in KINDS:
        raise ValueError(f"unknown job kind {kind!r}")
    if key:
        existing = db.query(Job).filter(Job.idempotency_key == key).first()
        if existing:
            return existing
    hour_ago = _now() - timedelta(hours=1)
    recent = db.query(Job).filter(Job.project_id == project_id, Job.created_at >= hour_ago).count()
    if recent >= get_settings().jobs_max_per_project_hour:
        log.warning("Job budget exhausted for project %s", project_id)
        return None
    if supersede_queued:
        q = db.query(Job).filter(Job.project_id == project_id, Job.kind == kind, Job.status == "queued")
        for old in q.all():
            old.status, old.updated_at = "superseded", _now()
    job = Job(
        project_id=project_id, user_id=user_id, kind=kind, payload=json.dumps(payload or {}),
        idempotency_key=key, status="queued", max_attempts=max_attempts, timeout_sec=timeout_sec,
        base_revision=current_revision(db, project_id), run_after=_now() + timedelta(seconds=delay_sec),
        created_at=_now(), updated_at=_now(),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def cancel(db: Session, job: Job) -> bool:
    if job.status in {"queued", "failed"}:
        job.status, job.updated_at = "cancelled", _now()
        db.commit()
        return True
    return False


def _reclaim_stale(db: Session) -> None:
    now = _now()
    for j in db.query(Job).filter(Job.status == "running").all():
        if j.locked_at and now - j.locked_at > timedelta(seconds=j.timeout_sec + 30):
            j.status = "queued" if j.attempts < j.max_attempts else "dead"
            j.error = "worker lost (stale lock)"
            j.updated_at = now
    db.flush()  # autoflush is off: make reclaimed state visible to the next query


def claim_next(db: Session) -> Job | None:
    _reclaim_stale(db)
    now = _now()
    busy = {pid for (pid,) in db.query(Job.project_id).filter(Job.status == "running").all()}
    q = db.query(Job.id, Job.project_id).filter(Job.status == "queued", Job.run_after <= now).order_by(Job.id)
    for job_id, project_id in q.all():
        if project_id in busy:
            continue
        # Compare-and-swap: only the worker whose UPDATE finds status='queued' claims
        # the job. The partial unique index uq_jobs_one_running_per_project rejects a
        # second concurrent claim for the same project at commit.
        try:
            claimed = db.execute(
                update(Job).where(Job.id == job_id, Job.status == "queued")
                .values(status="running", locked_at=now, updated_at=now, attempts=Job.attempts + 1)
            ).rowcount
            if claimed != 1:
                db.rollback()
                continue
            db.commit()
        except IntegrityError:  # another worker claimed a job for this project first
            db.rollback()
            busy.add(project_id)
            continue
        return db.get(Job, job_id)
    db.commit()  # persist reclaimed dead jobs even when nothing can be claimed
    return None


def emit_event(db: Session, project_id: int, type_: str, payload: dict[str, Any] | None = None) -> ProjectEvent:
    ev = ProjectEvent(project_id=project_id, type=type_, payload=json.dumps(payload or {}), created_at=_now())
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return ev


async def _notify(ev: ProjectEvent) -> None:
    await event_bus.publish(ev.project_id, {"type": "agent_event", "id": ev.id, "event": ev.type,
                                            "payload": json.loads(ev.payload or "{}")})


async def run_job(job_id: int) -> str:
    db = _session()
    try:
        job = db.get(Job, job_id)
        if not job or job.status != "running":
            return "skipped"
        fn = HANDLERS.get(job.kind)
        user = db.get(User, job.user_id) if job.user_id else None
        if fn is None:
            return _fail(db, job, f"no handler for {job.kind}", retry=False)
        ctx = JobContext(db, job, user, json.loads(job.payload or "{}"))
        try:
            result = await asyncio.wait_for(fn(ctx), timeout=job.timeout_sec)
        except StaleRevision as e:
            db.rollback()
            job = db.get(Job, job_id)
            return _fail(db, job, str(e), retry=True, backoff=0)
        except asyncio.TimeoutError:
            db.rollback()
            return _fail(db, db.get(Job, job_id), f"timed out after {job.timeout_sec}s", retry=True)
        except Exception as e:  # noqa: BLE001 - job boundary
            log.exception("job %s (%s) failed", job_id, job.kind)
            db.rollback()
            return _fail(db, db.get(Job, job_id), f"{type(e).__name__}: {e}", retry=True)
        db.refresh(job)
        if job.status == "cancelled":
            return "cancelled"
        job.status, job.result, job.error, job.updated_at = "succeeded", json.dumps(result or {}), "", _now()
        db.commit()  # persist before notifying
        ev = emit_event(db, job.project_id, f"{job.kind}.done", {"job_id": job.id, **(result or {})})
        await _notify(ev)
        return "succeeded"
    finally:
        db.close()


def _fail(db: Session, job: Job, error: str, *, retry: bool, backoff: float | None = None) -> str:
    job.error = error[:2000]
    if retry and job.attempts < job.max_attempts:
        delay = (2 ** job.attempts) * 2 if backoff is None else backoff
        job.status, job.run_after = "queued", _now() + timedelta(seconds=delay)
        outcome = "retry"
    else:
        job.status = "dead"
        outcome = "dead"
    job.updated_at = _now()
    db.commit()
    if outcome == "dead":
        emit_event(db, job.project_id, f"{job.kind}.failed", {"job_id": job.id, "error": job.error})
    return outcome


async def run_pending(limit: int = 20) -> int:
    """Run up to `limit` claimable jobs now. Used by the worker loop and tests."""
    done = 0
    while done < limit:
        db = _session()
        try:
            job = claim_next(db)
            jid = job.id if job else None
        finally:
            db.close()
        if jid is None:
            break
        await run_job(jid)
        done += 1
    return done


async def worker_loop(stop: asyncio.Event) -> None:
    poll = get_settings().jobs_poll_sec
    log.info("Job worker started")
    while not stop.is_set():
        try:
            n = await run_pending()
        except Exception:  # noqa: BLE001
            log.exception("job worker iteration failed")
            n = 0
        if n == 0:
            try:
                await asyncio.wait_for(stop.wait(), timeout=poll)
            except asyncio.TimeoutError:
                pass
    log.info("Job worker stopped")
