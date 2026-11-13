"""Authenticated, retry-safe copy-back from the customer's InDesign panel."""
import hashlib
import json

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.deps import ensure_project_access, get_current_user
from app.models import InDesignCopyBack, OutputDocument, User
from app.schemas import OutputOut
from app.services.event_bus import publish

router = APIRouter(prefix="/projects/{project_id}/indesign", tags=["indesign"])


class CopyBackRequest(BaseModel):
    request_id: str = Field(min_length=16, max_length=128, pattern=r'^[a-zA-Z0-9_-]+$')
    title: str = Field(min_length=1, max_length=200)
    content_markdown: str = Field(min_length=1, max_length=200000)
    source_document: str = Field(min_length=1, max_length=255)
    source_output_ids: list[int] = Field(default_factory=list, max_length=100)


@router.post("/copy-back", response_model=OutputOut)
async def copy_back(project_id: int, payload: CopyBackRequest, response: Response,
                    db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_project_access(project_id, db, user, min_role="member")
    if not payload.title.strip() or not payload.content_markdown.strip():
        raise HTTPException(422, "A title and non-empty copy are required")
    fingerprint = hashlib.sha256(json.dumps(payload.model_dump(exclude={'request_id'}), sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def replay():
        prior = db.query(InDesignCopyBack).filter_by(user_id=user.id, project_id=project_id, request_id=payload.request_id).first()
        if not prior:
            return None
        if prior.payload_hash != fingerprint:
            raise HTTPException(409, "The request ID was already used for different copy")
        output = db.get(OutputDocument, prior.output_id)
        if not output:
            raise HTTPException(409, "The previous copy-back draft was removed; preview again")
        return output

    existing = replay()
    if existing:
        return existing
    ids = set(payload.source_output_ids)
    if ids:
        valid = {row.id for row in db.query(OutputDocument).filter(OutputDocument.project_id == project_id, OutputDocument.id.in_(ids)).all()}
        if valid != ids:
            raise HTTPException(422, "Source outputs must belong to the selected project")
    output = OutputDocument(
        project_id=project_id, title=payload.title.strip(), output_type="client_review",
        content_markdown=payload.content_markdown, status="draft",
        content_json=json.dumps({'source': 'indesign', 'source_document': payload.source_document,
                                 'source_output_ids': sorted(ids), 'request_id': payload.request_id}, ensure_ascii=False),
    )
    try:
        db.add(output)
        db.flush()
        db.add(InDesignCopyBack(user_id=user.id, project_id=project_id, request_id=payload.request_id,
                               payload_hash=fingerprint, output_id=output.id))
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = replay()
        if existing:
            return existing
        raise
    db.refresh(output)
    response.status_code = 201
    await publish(project_id, {"type": "output_created", "output_id": output.id, "title": output.title, "user": user.name})
    return output
