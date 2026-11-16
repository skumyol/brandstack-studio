import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.deps import ensure_project_access, get_current_user
from app.models import Job, ProjectEvent, User
from app.services import agent_roles as roles
from app.services import jobs as jobs_svc

router = APIRouter(tags=["agents"])


class RoleSettingIn(BaseModel):
    provider: str = "auto"
    model: str = "auto"
    enabled: bool = True
    mode: str = "apply"
    options: dict[str, Any] = {}


@router.get("/agent-settings")
def list_settings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return {"roles": roles.list_role_configs(db, user)}


@router.put("/agent-settings/{role}")
def put_setting(role: str, payload: RoleSettingIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    try:
        cfg = roles.save_role_config(db, user, role, **payload.model_dump())
    except KeyError:
        raise HTTPException(404, "Unknown agent role")
    except ValueError as e:
        raise HTTPException(422, str(e))
    return next(item for item in roles.list_role_configs(db, user) if item["role"] == cfg.role)


@router.delete("/agent-settings/{role}")
def reset_setting(role: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if role not in roles.ROLE_DEFAULTS:
        raise HTTPException(404, "Unknown agent role")
    roles.reset_role_config(db, user, role)
    return {"ok": True}


def _job_out(j: Job) -> dict:
    return {"id": j.id, "kind": j.kind, "status": j.status, "attempts": j.attempts, "error": j.error,
            "result": json.loads(j.result or "{}"), "created_at": j.created_at.isoformat(),
            "updated_at": j.updated_at.isoformat()}


@router.get("/projects/{project_id}/jobs")
def list_jobs(project_id: int, status: str | None = None, limit: int = 50,
              db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_project_access(project_id, db, user)
    q = db.query(Job).filter(Job.project_id == project_id)
    if status:
        q = q.filter(Job.status == status)
    return [_job_out(j) for j in q.order_by(Job.id.desc()).limit(min(limit, 200)).all()]


@router.post("/projects/{project_id}/jobs/{job_id}/cancel")
def cancel_job(project_id: int, job_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_project_access(project_id, db, user, min_role="member")
    job = db.query(Job).filter(Job.id == job_id, Job.project_id == project_id).first()
    if not job:
        raise HTTPException(404, "Job not found")
    return {"cancelled": jobs_svc.cancel(db, job)}


@router.post("/projects/{project_id}/jobs/{job_id}/retry")
def retry_job(project_id: int, job_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_project_access(project_id, db, user, min_role="member")
    job = db.query(Job).filter(Job.id == job_id, Job.project_id == project_id).first()
    if not job:
        raise HTTPException(404, "Job not found")
    if job.status not in {"dead", "cancelled", "failed"}:
        raise HTTPException(409, "Only dead or cancelled jobs can be retried")
    job.status, job.attempts, job.error = "queued", 0, ""
    db.commit()
    return _job_out(job)


@router.get("/projects/{project_id}/agent-events")
def replay_events(project_id: int, after: int = 0, limit: int = 200,
                  db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Missed-event recovery: reconnecting clients pass the last event id they saw."""
    ensure_project_access(project_id, db, user)
    rows = db.query(ProjectEvent).filter(ProjectEvent.project_id == project_id, ProjectEvent.id > after) \
        .order_by(ProjectEvent.id).limit(min(limit, 500)).all()
    return {"events": [{"id": e.id, "type": e.type, "payload": json.loads(e.payload or "{}"),
                        "created_at": e.created_at.isoformat()} for e in rows],
            "last_id": rows[-1].id if rows else after}


class SearchIn(BaseModel):
    query: str
    collections: list[str] = ["knowledge", "source", "conversation", "artifact"]
    k: int = 8


@router.post("/projects/{project_id}/search")
async def search_project(project_id: int, payload: SearchIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.services.retrieval import COLLECTIONS, hybrid_search
    ensure_project_access(project_id, db, user)
    cols = tuple(c for c in payload.collections if c in COLLECTIONS) or COLLECTIONS
    return {"results": await hybrid_search(db, user, project_id, payload.query, collections=cols, k=min(payload.k, 25))}


@router.post("/projects/{project_id}/reindex")
def reindex(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_project_access(project_id, db, user, min_role="member")
    job = jobs_svc.enqueue(db, project_id, "embeddings.reindex", user_id=user.id, timeout_sec=600)
    return {"job_id": job.id if job else None}


class ResearchIn(BaseModel):
    question: str
    scope: str = ""


@router.post("/projects/{project_id}/research")
def request_research(project_id: int, payload: ResearchIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """User-requested research runs immediately (no approval step)."""
    from app.services.delegation import TaskSpec, delegate
    project = ensure_project_access(project_id, db, user, min_role="member")
    spec = TaskSpec(kind="research", objective=payload.question, scope=payload.scope, initiated_by="user")
    job = delegate(db, project, spec, user_id=user.id)
    return {"job_id": job.id if job else None, "status": job.status if job else "budget_exhausted"}


@router.get("/projects/{project_id}/research")
def list_research(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.models import ResearchNote
    from app.services.research import note_out
    ensure_project_access(project_id, db, user)
    rows = db.query(ResearchNote).filter(ResearchNote.project_id == project_id).order_by(ResearchNote.id.desc()).all()
    return [note_out(n) for n in rows]


@router.get("/projects/{project_id}/research/{note_id}")
def get_research(project_id: int, note_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.models import ResearchNote
    from app.services.research import note_out
    ensure_project_access(project_id, db, user)
    n = db.query(ResearchNote).filter(ResearchNote.id == note_id, ResearchNote.project_id == project_id).first()
    if not n:
        raise HTTPException(404, "Research note not found")
    return note_out(n)


@router.post("/projects/{project_id}/jobs/{job_id}/approve")
def approve_job(project_id: int, job_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.services.delegation import approve
    ensure_project_access(project_id, db, user, min_role="member")
    job = db.query(Job).filter(Job.id == job_id, Job.project_id == project_id).first()
    if not job:
        raise HTTPException(404, "Job not found")
    return {"approved": approve(db, job)}


@router.post("/projects/{project_id}/jobs/{job_id}/reject")
def reject_job(project_id: int, job_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.services.delegation import reject
    ensure_project_access(project_id, db, user, min_role="member")
    job = db.query(Job).filter(Job.id == job_id, Job.project_id == project_id).first()
    if not job:
        raise HTTPException(404, "Job not found")
    return {"rejected": reject(db, job)}


@router.get("/features")
def feature_flags(user: User = Depends(get_current_user)):
    from app.core.config import get_settings
    st = get_settings()
    return {"chat_first_workspace": st.feature_chat_first_workspace, "artifacts": st.feature_artifacts,
            "research": st.feature_research}


@router.get("/projects/{project_id}/knowledge-shadow")
def shadow_report(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Shadow-mode comparison: what the Memory Curator *would* have written vs. current knowledge."""
    from app.services import knowledge as kn
    ensure_project_access(project_id, db, user)
    live = {(r.subject, r.content.strip().lower()): r for r in kn.active_records(db, project_id)}
    by_subject = {}
    for r in live.values():
        by_subject.setdefault(r.subject, []).append(r)
    jobs = db.query(Job).filter(Job.project_id == project_id, Job.kind == "memory.curate", Job.status == "succeeded") \
        .order_by(Job.id).all()
    rows, counts = [], {"already_known": 0, "new": 0, "conflicts": 0, "revisions": 0}
    for j in jobs:
        res = json.loads(j.result or "{}")
        if res.get("mode") != "shadow":
            continue
        for op in res.get("ops", []):
            if op["op"] == "revise":
                verdict = "revisions"
            elif (op.get("subject"), op["content"].strip().lower()) in live:
                verdict = "already_known"
            elif op.get("subject") in by_subject:
                verdict = "conflicts"
            else:
                verdict = "new"
            counts[verdict] += 1
            rows.append({"job_id": j.id, "verdict": verdict, "op": op})
    total = sum(counts.values())
    return {"counts": counts, "total": total, "ops": rows[-100:]}
