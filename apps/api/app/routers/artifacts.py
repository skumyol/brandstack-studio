import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.deps import ensure_project_access, get_current_user
from app.models import Artifact, ArtifactCritique, User
from app.services import artifacts as A
from app.services import jobs

router = APIRouter(prefix="/projects/{project_id}/artifacts", tags=["artifacts"])


def _get(db: Session, project_id: int, aid: int) -> Artifact:
    art = db.query(Artifact).filter(Artifact.id == aid, Artifact.project_id == project_id).first()
    if not art:
        raise HTTPException(404, "Artifact not found")
    return art


def _guard(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except A.StaleArtifact as e:
        raise HTTPException(409, {"message": "Artifact changed; reload and retry", "current_version": e.current})
    except A.ArtifactError as e:
        raise HTTPException(422, str(e))


class CreateIn(BaseModel):
    kind: str
    title: str = Field(min_length=1, max_length=255)
    sections: list[dict[str, Any]]
    direction_group: str = ""
    status: str = "drafting"
    depends_on: list[int] = []


class GenerateIn(BaseModel):
    kind: str
    instructions: str = Field(min_length=4, max_length=4000)
    count: int = Field(1, ge=1, le=4)
    direction_group: str = ""


class SectionEditIn(BaseModel):
    body: str | None = None
    title: str | None = None
    base_version: int


class SectionAcceptIn(BaseModel):
    base_version: int
    accepted: bool = True


class TransitionIn(BaseModel):
    to: str


class ApproveIn(BaseModel):
    reason: str = ""
    set_aside: list[dict[str, Any]] = []
    override: bool = False


@router.get("")
def list_artifacts(project_id: int, kind: str | None = None, status: str | None = None,
                   db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_project_access(project_id, db, user)
    q = db.query(Artifact).filter(Artifact.project_id == project_id)
    if kind:
        q = q.filter(Artifact.kind == kind)
    if status:
        q = q.filter(Artifact.status == status)
    return [A.artifact_out(db, a, with_sections=False) for a in q.order_by(Artifact.id.desc()).all()]


@router.post("")
def create(project_id: int, payload: CreateIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_project_access(project_id, db, user, min_role="member")
    art = _guard(A.create_artifact, db, project, payload.kind, payload.title, payload.sections, actor="user",
                 direction_group=payload.direction_group, status=payload.status, depends_on_artifacts=payload.depends_on)
    return A.artifact_out(db, art)


@router.post("/generate")
def generate(project_id: int, payload: GenerateIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """The user authorised this work, so it is queued directly. Output lands as drafts, never approved."""
    ensure_project_access(project_id, db, user, min_role="member")
    if payload.kind not in A.KINDS:
        raise HTTPException(422, f"Unknown artifact kind {payload.kind!r}")
    job = jobs.enqueue(db, project_id, "artifact.generate", payload.model_dump(), user_id=user.id, timeout_sec=420)
    return {"job_id": job.id if job else None}


@router.get("/{artifact_id}")
def read(project_id: int, artifact_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_project_access(project_id, db, user)
    return A.artifact_out(db, _get(db, project_id, artifact_id))


@router.get("/{artifact_id}/versions/{version}")
def read_version(project_id: int, artifact_id: int, version: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_project_access(project_id, db, user)
    art = _get(db, project_id, artifact_id)
    row = _guard(A.version_row, db, art, version)
    return {"version": row.version, "author": row.author, "note": row.note, "sections": A.sections_of(row),
            "created_at": row.created_at.isoformat()}


@router.get("/{artifact_id}/history")
def history(project_id: int, artifact_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.models import ArtifactVersion
    ensure_project_access(project_id, db, user)
    art = _get(db, project_id, artifact_id)
    rows = db.query(ArtifactVersion).filter(ArtifactVersion.artifact_id == art.id).order_by(ArtifactVersion.version).all()
    return [{"version": r.version, "author": r.author, "note": r.note, "created_at": r.created_at.isoformat()} for r in rows]


@router.patch("/{artifact_id}/sections/{section_id}")
def edit_section(project_id: int, artifact_id: int, section_id: str, payload: SectionEditIn,
                 db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_project_access(project_id, db, user, min_role="member")
    art = _get(db, project_id, artifact_id)
    _guard(A.edit_section, db, art, section_id, body=payload.body, title=payload.title, actor="user", base_version=payload.base_version)
    return A.artifact_out(db, art)


@router.post("/{artifact_id}/sections/{section_id}/accept")
def accept_section(project_id: int, artifact_id: int, section_id: str, payload: SectionAcceptIn,
                   db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_project_access(project_id, db, user, min_role="member")
    art = _get(db, project_id, artifact_id)
    _guard(A.accept_section, db, art, section_id, base_version=payload.base_version, accepted=payload.accepted)
    return A.artifact_out(db, art)


@router.post("/{artifact_id}/transition")
def transition(project_id: int, artifact_id: int, payload: TransitionIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_project_access(project_id, db, user, min_role="member")
    art = _get(db, project_id, artifact_id)
    _guard(A.transition, db, art, payload.to, actor="user", user_id=user.id)
    return A.artifact_out(db, art, with_sections=False)


@router.post("/{artifact_id}/approve")
def approve(project_id: int, artifact_id: int, payload: ApproveIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_project_access(project_id, db, user, min_role="member")
    art = _get(db, project_id, artifact_id)
    _guard(A.approve, db, project, art, reason=payload.reason, set_aside=payload.set_aside, override=payload.override)
    return A.artifact_out(db, art, with_sections=False)


@router.post("/{artifact_id}/acknowledge")
def acknowledge(project_id: int, artifact_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_project_access(project_id, db, user, min_role="member")
    art = _get(db, project_id, artifact_id)
    return A.artifact_out(db, A.acknowledge(db, art), with_sections=False)


@router.post("/{artifact_id}/review")
def request_review(project_id: int, artifact_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Ask the Strategy Critic to review the current version now."""
    ensure_project_access(project_id, db, user, min_role="member")
    art = _get(db, project_id, artifact_id)
    job = jobs.enqueue(db, project_id, "critique.run", {"spec": {"kind": "critique", "objective": f"Review {art.title}", "artifact_id": art.id}},
                       user_id=user.id, key=f"critique:{art.id}:{art.current_version}:manual", timeout_sec=900)
    return {"job_id": job.id if job else None}


@router.get("/{artifact_id}/dependents")
def dependents(project_id: int, artifact_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.models import ArtifactDependency
    ensure_project_access(project_id, db, user)
    art = _get(db, project_id, artifact_id)
    rows = db.query(ArtifactDependency).filter(ArtifactDependency.depends_on_artifact_id == art.id).all()
    return [A.artifact_out(db, db.get(Artifact, r.artifact_id), with_sections=False) for r in rows]
