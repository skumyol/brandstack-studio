import json
import uuid
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.deps import get_current_user
from app.models import ApprovalRecord, ClientAccess, FeedbackItem, Organization, OutputDocument, PresentationSlide, Project, StyleProfile, User
from app.routers.projects import ensure_owner
from app.schemas import ClientAccessCreate, ClientAccessOut, ClientFeedbackCreate, ClientSignatureRequest, PresentationSlideOut
from app.services.event_bus import publish
from app.services.narration import fallback_narration, generate_narration, narration_failed

router = APIRouter(tags=["client-access"])


@router.post("/projects/{project_id}/client-access", response_model=ClientAccessOut)
def create_client_access(project_id: int, payload: ClientAccessCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_owner(project_id, db, user)
    token = uuid.uuid4().hex
    expires_at = None
    if payload.expires_days:
        expires_at = datetime.now(timezone.utc) + timedelta(days=payload.expires_days)
    access = ClientAccess(
        project_id=project.id,
        email=payload.email,
        token=token,
        role=payload.role,
        expires_at=expires_at,
    )
    db.add(access); db.commit(); db.refresh(access)
    return access


@router.get("/projects/{project_id}/client-access", response_model=list[ClientAccessOut])
def list_client_access(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_owner(project_id, db, user)
    return db.query(ClientAccess).filter(ClientAccess.project_id == project.id).order_by(ClientAccess.created_at.desc()).all()


@router.delete("/projects/{project_id}/client-access/{access_id}")
def revoke_client_access(project_id: int, access_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_owner(project_id, db, user)
    access = db.query(ClientAccess).filter(ClientAccess.id == access_id, ClientAccess.project_id == project.id).first()
    if not access:
        raise HTTPException(status_code=404, detail="Access link not found")
    db.delete(access); db.commit()
    return {"ok": True}


@router.get("/client/{token}")
def get_client_view(token: str, db: Session = Depends(get_db)):
    access = db.query(ClientAccess).filter(ClientAccess.token == token).first()
    if not access:
        raise HTTPException(status_code=404, detail="Invalid link")
    if access.expires_at and access.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=403, detail="Link expired")
    project = db.query(Project).filter(Project.id == access.project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    org = db.query(Organization).filter_by(id=project.org_id).first() if project.org_id else None
    style = db.query(StyleProfile).filter(StyleProfile.id == project.style_profile_id).first() if project.style_profile_id else None
    outputs = db.query(OutputDocument).filter(
        OutputDocument.project_id == project.id,
        OutputDocument.status.in_(["reviewed", "approved", "used_in_deck"]),
    ).order_by(OutputDocument.created_at.asc()).all()
    return {
        "project_name": project.name,
        "project_type": project.project_type,
        "client_name": project.client_name,
        "role": access.role,
        "welcome_message": org.portal_welcome_message if org else "Welcome to your project review.",
        "branding": {
            "logo_url": org.logo_url if org else "",
            "primary_color": org.primary_color if org else (style.accent if style else "#242321"),
            "secondary_color": org.secondary_color if org else "#F6F1EA",
            "font": style.font if style else "Georgia",
        },
        "outputs": [
            {
                "id": o.id,
                "title": o.title,
                "output_type": o.output_type,
                "content_markdown": o.content_markdown,
                "status": o.status,
            }
            for o in outputs
        ],
    }


def _get_access(token: str, db: Session) -> ClientAccess:
    access = db.query(ClientAccess).filter(ClientAccess.token == token).first()
    if not access:
        raise HTTPException(status_code=404, detail="Invalid link")
    if access.expires_at and access.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=403, detail="Link expired")
    return access


@router.get("/client/{token}/feedback")
def list_client_feedback(token: str, db: Session = Depends(get_db)):
    access = _get_access(token, db)
    return db.query(FeedbackItem).filter(FeedbackItem.project_id == access.project_id).order_by(FeedbackItem.created_at.desc()).all()


@router.post("/client/{token}/feedback")
async def submit_client_feedback(token: str, payload: ClientFeedbackCreate, db: Session = Depends(get_db)):
    access = _get_access(token, db)
    if access.role != "commenter":
        raise HTTPException(status_code=403, detail="This link is view-only")
    if payload.action not in {"approve", "reject", "comment"}:
        raise HTTPException(status_code=400, detail="Invalid feedback action")
    if payload.action in {"approve", "reject"} and not payload.output_document_id:
        raise HTTPException(status_code=400, detail="An output is required for approval decisions")
    if payload.output_document_id and not db.query(OutputDocument).filter(OutputDocument.id == payload.output_document_id, OutputDocument.project_id == access.project_id).first():
        raise HTTPException(status_code=404, detail="Output not found in this project")
    feedback = FeedbackItem(project_id=access.project_id, output_document_id=payload.output_document_id, stakeholder=payload.stakeholder, feedback_text=payload.feedback_text, severity="normal", status="open", action=payload.action)
    db.add(feedback); db.commit(); db.refresh(feedback)
    await publish(access.project_id, {"type": "client_feedback", "feedback_id": feedback.id, "output_id": feedback.output_document_id, "action": feedback.action})
    return {"ok": True, "id": feedback.id}


@router.get("/client/{token}/presentation", response_model=list[PresentationSlideOut])
async def client_presentation(token: str, db: Session = Depends(get_db)):
    access = _get_access(token, db)
    project = db.query(Project).filter(Project.id == access.project_id).first()
    slides = db.query(PresentationSlide).filter(PresentationSlide.project_id == project.id).order_by(PresentationSlide.slide_index.asc()).all()
    if not slides:
        outputs = db.query(OutputDocument).filter(OutputDocument.project_id == project.id, OutputDocument.status.in_(["reviewed", "approved", "used_in_deck"])).order_by(OutputDocument.created_at.asc()).all()
        owner = db.query(User).filter(User.id == project.owner_id).first()
        for index, output in enumerate(outputs):
            slide = PresentationSlide(project_id=project.id, output_document_id=output.id, slide_index=index, title=output.title, content=output.content_markdown, slide_type="output")
            slide.narration = await generate_narration(db, owner, output.title, output.content_markdown) if owner else ""
            db.add(slide)
        db.commit()
        slides = db.query(PresentationSlide).filter(PresentationSlide.project_id == project.id).order_by(PresentationSlide.slide_index.asc()).all()
    repaired = False
    for slide in slides:
        if narration_failed(slide.narration):
            slide.narration = fallback_narration(slide.title, slide.content)
            repaired = True
    if repaired:
        db.commit()
    return slides


def _client_output(token: str, output_id: int, db: Session):
    access = _get_access(token, db)
    output = db.query(OutputDocument).filter(OutputDocument.id == output_id, OutputDocument.project_id == access.project_id).first()
    if not output:
        raise HTTPException(status_code=404, detail="Output not found in this project")
    return access, output


@router.post("/client/{token}/outputs/{output_id}/sign")
def sign_client_output(token: str, output_id: int, payload: ClientSignatureRequest, request: Request, db: Session = Depends(get_db)):
    access, output = _client_output(token, output_id, db)
    if access.role != "commenter" or not payload.agreed or not payload.signature_text.strip():
        raise HTTPException(status_code=403, detail="A commenter role, agreement, and signature are required")
    record = ApprovalRecord(output_document_id=output.id, user_id=output.project.owner_id, action="signed", comment=payload.comment, signature_text=payload.signature_text, signer_name=payload.signer_name, signer_email=payload.signer_email, signer_ip=request.client.host if request.client else "", client_access_id=access.id, stage="client_review")
    db.add(record); db.commit(); db.refresh(record)
    return {"ok": True, "approval_id": record.id}


@router.post("/client/{token}/outputs/{output_id}/approve")
def approve_client_output(token: str, output_id: int, payload: ClientSignatureRequest, request: Request, db: Session = Depends(get_db)):
    access, output = _client_output(token, output_id, db)
    if access.role != "commenter" or not payload.agreed or not payload.signature_text.strip():
        raise HTTPException(status_code=403, detail="A commenter role, agreement, and signature are required")
    output.status = "approved"
    db.add(ApprovalRecord(output_document_id=output.id, user_id=output.project.owner_id, action="approved", comment=payload.comment, signature_text=payload.signature_text, signer_name=payload.signer_name, signer_email=payload.signer_email, signer_ip=request.client.host if request.client else "", client_access_id=access.id, stage="approved"))
    db.commit()
    return {"ok": True, "status": output.status}


@router.post("/client/{token}/outputs/{output_id}/reject")
def reject_client_output(token: str, output_id: int, payload: ClientSignatureRequest, request: Request, db: Session = Depends(get_db)):
    access, output = _client_output(token, output_id, db)
    if access.role != "commenter" or not payload.agreed or not payload.signature_text.strip():
        raise HTTPException(status_code=403, detail="A commenter role, agreement, and signature are required")
    output.status = "rejected"
    db.add(ApprovalRecord(output_document_id=output.id, user_id=output.project.owner_id, action="rejected", comment=payload.comment, signature_text=payload.signature_text, signer_name=payload.signer_name, signer_email=payload.signer_email, signer_ip=request.client.host if request.client else "", client_access_id=access.id, stage="rejected"))
    db.commit()
    return {"ok": True, "status": output.status}
