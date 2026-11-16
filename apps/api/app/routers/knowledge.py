from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.deps import ensure_project_access, get_current_user
from app.models import KnowledgeRecord, User
from app.services import knowledge as kn

router = APIRouter(prefix="/projects/{project_id}/knowledge", tags=["knowledge"])


class KnowledgeOut(BaseModel):
    id: int
    subject: str
    content: str
    category: str
    source_type: str
    source_ref: str
    status: str
    authority: str
    verified: bool
    supersedes_id: int | None
    conflicts_with_id: int | None
    reason: str
    created_by: str
    revision: int
    model_config = {"from_attributes": True}


class PatchOp(BaseModel):
    op: Literal["add", "revise", "accept", "reject"]
    subject: str | None = None
    content: str | None = None
    category: str = "fact"
    source_type: str = "user_message"
    source_ref: dict[str, Any] | None = None
    authority: Literal["inferred", "source_supported", "user_stated", "user_confirmed"] | None = None
    reason: str = ""
    target_id: int | None = None


class PatchIn(BaseModel):
    base_revision: int
    ops: list[PatchOp] = Field(min_length=1, max_length=50)
    summary: str = ""


@router.get("")
def list_knowledge(project_id: int, status: str | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_project_access(project_id, db, user)
    q = db.query(KnowledgeRecord).filter(KnowledgeRecord.project_id == project_id)
    q = q.filter(KnowledgeRecord.status == status) if status else q.filter(KnowledgeRecord.status.in_(["accepted", "proposed"]))
    return {
        "revision": kn.current_revision(db, project_id),
        "records": [KnowledgeOut.model_validate(r) for r in q.order_by(KnowledgeRecord.subject, KnowledgeRecord.id).all()],
    }


@router.get("/{record_id}/history", response_model=list[KnowledgeOut])
def record_history(project_id: int, record_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_project_access(project_id, db, user)
    chain = kn.history(db, record_id)
    if not chain or chain[0].project_id != project_id:
        raise HTTPException(404, "Record not found")
    return chain


@router.post("/patch")
def patch_knowledge(project_id: int, payload: PatchIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_project_access(project_id, db, user, min_role="member")
    try:
        out = kn.commit_patch(
            db, project, [o.model_dump(exclude_none=True) for o in payload.ops],
            base_revision=payload.base_revision, actor="user", summary=payload.summary,
        )
    except kn.StaleRevision as e:
        raise HTTPException(409, {"message": "Project changed; refresh and retry", "current_revision": e.current})
    except kn.KnowledgeError as e:
        raise HTTPException(422, str(e))
    return {"revision": out["revision"], "records": [KnowledgeOut.model_validate(r) for r in out["records"]]}


@router.post("/backfill")
def backfill(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_project_access(project_id, db, user, min_role="member")
    return {"imported": kn.backfill_from_brief(db, project)}
