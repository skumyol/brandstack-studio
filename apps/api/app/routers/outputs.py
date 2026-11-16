import json
import asyncio
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.deps import get_current_user
from app.models import ApprovalRecord, Critique, OutputDocument, OutputVersion, ProviderKey, User
from app.routers.projects import ensure_owner, ensure_editor
from app.schemas import ApprovalAction, ApprovalRecordOut, AskAIRequest, AskAIOut, CritiqueOut, CritiqueRequest, OutputCreate, OutputOut, OutputStatusUpdate, OutputUpdate, OutputVersionOut
from app.services.model_router import ModelRouter
from app.services.agent_prompts import apply_role_instructions
from app.services.prompts import build_critique_prompt, parse_critique_scores, validate_critique_scores
from app.services.workflow import complete_step
from app.services.event_bus import subscribe, unsubscribe, publish

router = APIRouter(tags=["outputs"])


async def _try_generate_embedding(output_id: int, content: str, db: Session, user: User, project_id: int = 0) -> None:
    """Best-effort chunked indexing — silently fails if no provider available."""
    try:
        from app.services.embedding_service import index_document
        text = (content or "")[:8000]
        if not text.strip():
            return
        await index_document(db, "output", output_id, project_id, text, user)
    except Exception:
        pass  # Non-critical — search will fall back to ILIKE


def ensure_output(output_id: int, db: Session, user: User) -> OutputDocument:
    row = db.query(OutputDocument).filter(OutputDocument.id == output_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Output not found")
    ensure_owner(row.project_id, db, user)
    return row

def ensure_output_editor(output_id: int, db: Session, user: User) -> OutputDocument:
    row = ensure_output(output_id, db, user)
    ensure_editor(row.project_id, db, user)
    return row

@router.get("/projects/{project_id}/outputs", response_model=list[OutputOut])
def list_outputs(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_owner(project_id, db, user)
    return db.query(OutputDocument).filter(OutputDocument.project_id == project_id).order_by(OutputDocument.updated_at.desc()).all()

@router.post("/projects/{project_id}/outputs", response_model=OutputOut)
async def create_output(project_id: int, payload: OutputCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_editor(project_id, db, user)
    row = OutputDocument(project_id=project.id, title=payload.title, output_type=payload.output_type, content_markdown=payload.content_markdown, content_json=json.dumps(payload.content_json), agent_id=payload.agent_id, model_id=payload.model_id)
    if payload.content_markdown.strip():
        complete_step(project, payload.output_type)
    db.add(row); db.commit(); db.refresh(row)
    # Generate embedding (best-effort, non-blocking)
    await _try_generate_embedding(row.id, row.content_markdown, db, user, project.id)
    await publish(project.id, {"type": "output_created", "output_id": row.id, "title": row.title, "user": user.name})
    return row

@router.patch("/outputs/{output_id}/status", response_model=OutputOut)
async def update_output_status(output_id: int, payload: OutputStatusUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    valid_statuses = {"draft", "reviewed", "approved", "rejected", "used_in_deck"}
    if payload.status not in valid_statuses:
        raise HTTPException(status_code=400, detail=f"Invalid status. Must be one of: {valid_statuses}")
    row = ensure_output_editor(output_id, db, user)
    if payload.status != row.status and payload.status in {"reviewed", "approved", "rejected"}:
        action = {"reviewed": "submitted", "approved": "approved", "rejected": "rejected"}[payload.status]
        db.add(ApprovalRecord(output_document_id=row.id, user_id=user.id, action=action, comment="Status updated by the studio", stage=payload.status))
    row.status = payload.status
    db.commit(); db.refresh(row)
    await publish(row.project_id, {"type": "output_status_changed", "output_id": row.id, "status": row.status, "user": user.name})
    return row

@router.put("/outputs/{output_id}", response_model=OutputOut)
async def update_output(output_id: int, payload: OutputUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = ensure_output_editor(output_id, db, user)
    changed = row.content_markdown != payload.content_markdown or bool(payload.title and row.title != payload.title)
    db.add(OutputVersion(
        output_document_id=row.id,
        version=row.version,
        content_markdown=row.content_markdown,
    ))
    row.version += 1
    if payload.title:
        row.title = payload.title
    row.content_markdown = payload.content_markdown
    row.content_json = json.dumps(payload.content_json)
    if changed and row.status in {"reviewed", "approved", "used_in_deck", "rejected"}:
        # Approval belongs to the reviewed revision. Keep new work private until
        # the studio deliberately submits it for the next review.
        row.status = "draft"
    row.updated_at = datetime.now(timezone.utc)
    db.commit(); db.refresh(row)
    # Generate embedding (best-effort, non-blocking)
    await _try_generate_embedding(row.id, row.content_markdown, db, user, row.project_id)
    await publish(row.project_id, {"type": "output_updated", "output_id": row.id, "title": row.title, "version": row.version, "user": user.name})
    return row

@router.get("/projects/{project_id}/outputs/events")
async def output_events(
    project_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """SSE stream for real-time output change notifications.

    Clients subscribe via EventSource and receive events when outputs are
    created, updated, status-changed, submitted, approved, or rejected.
    """
    ensure_owner(project_id, db, user)
    q = subscribe(project_id)

    async def event_generator():
        try:
            yield f"event: connected\ndata: {json.dumps({'project_id': project_id, 'user': user.name})}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(q.get(), timeout=15.0)
                    yield f"event: {event.get('type', 'change')}\ndata: {json.dumps(event)}\n\n"
                except asyncio.TimeoutError:
                    yield f"event: ping\ndata: {json.dumps({'ts': datetime.now(timezone.utc).isoformat()})}\n\n"
        finally:
            unsubscribe(project_id, q)

    return StreamingResponse(event_generator(), media_type="text/event-stream", headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})


@router.get("/outputs/{output_id}/versions", response_model=list[OutputVersionOut])
def list_output_versions(output_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = ensure_output(output_id, db, user)
    return db.query(OutputVersion).filter(OutputVersion.output_document_id == output_id).order_by(OutputVersion.version.desc()).all()

@router.post("/outputs/{output_id}/critique", response_model=CritiqueOut)
async def critique_output(output_id: int, payload: CritiqueRequest = CritiqueRequest(), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = ensure_output_editor(output_id, db, user)
    context = row.project.brief.content_markdown if row.project.brief else row.project.name
    messages = build_critique_prompt(row.content_markdown, context, mode=payload.mode)
    messages = apply_role_instructions(db, user, "strategy_critic", messages)

    provider = payload.provider
    model = payload.model
    if not provider:
        default_key = db.query(ProviderKey).filter(ProviderKey.user_id == user.id, ProviderKey.is_default == True).first()
        if default_key:
            provider = default_key.provider
            model = default_key.default_model or "mock-brandstack"
        else:
            provider = "mock"
            model = "mock-brandstack"

    content = await ModelRouter(db, user).complete(
        provider, model, messages,
        usage={"project_id": row.project_id, "agent": "red_team_critic", "workflow_step": "critique"},
    )
    scores = parse_critique_scores(content)
    validation_errors = validate_critique_scores(scores)
    critique = Critique(output_document_id=row.id, content_markdown=content, scores_json=json.dumps(scores))
    if validation_errors:
        critique.content_markdown = content + "\n\n---\n\n> ⚠️ **Score validation issues:** " + "; ".join(validation_errors)
    db.add(critique); db.commit(); db.refresh(critique)
    return critique


@router.post("/outputs/{output_id}/submit", response_model=OutputOut)
async def submit_for_review(output_id: int, payload: ApprovalAction = ApprovalAction(), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = ensure_output_editor(output_id, db, user)
    if row.status != "draft":
        raise HTTPException(status_code=400, detail=f"Cannot submit output with status '{row.status}'. Must be 'draft'.")
    row.status = "reviewed"
    db.add(ApprovalRecord(output_document_id=row.id, user_id=user.id, action="submitted", comment=payload.comment))
    db.commit(); db.refresh(row)
    await publish(row.project_id, {"type": "output_submitted", "output_id": row.id, "user": user.name})
    return row


@router.post("/outputs/{output_id}/approve", response_model=OutputOut)
async def approve_output(output_id: int, payload: ApprovalAction = ApprovalAction(), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = ensure_output_editor(output_id, db, user)
    if row.status != "reviewed":
        raise HTTPException(status_code=400, detail=f"Cannot approve output with status '{row.status}'. Must be 'reviewed'.")
    row.status = "approved"
    db.add(ApprovalRecord(output_document_id=row.id, user_id=user.id, action="approved", comment=payload.comment))
    db.commit(); db.refresh(row)
    await publish(row.project_id, {"type": "output_approved", "output_id": row.id, "user": user.name})
    return row


@router.post("/outputs/{output_id}/reject", response_model=OutputOut)
async def reject_output(output_id: int, payload: ApprovalAction = ApprovalAction(), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = ensure_output_editor(output_id, db, user)
    if row.status != "reviewed":
        raise HTTPException(status_code=400, detail=f"Cannot reject output with status '{row.status}'. Must be 'reviewed'.")
    row.status = "rejected"
    db.add(ApprovalRecord(output_document_id=row.id, user_id=user.id, action="rejected", comment=payload.comment))
    db.commit(); db.refresh(row)
    await publish(row.project_id, {"type": "output_rejected", "output_id": row.id, "user": user.name})
    return row


@router.get("/outputs/{output_id}/approvals", response_model=list[ApprovalRecordOut])
def list_approvals(output_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = ensure_output(output_id, db, user)
    records = db.query(ApprovalRecord).filter(ApprovalRecord.output_document_id == row.id).order_by(ApprovalRecord.created_at.desc()).all()
    result = []
    for r in records:
        u = db.query(User).filter(User.id == r.user_id).first()
        result.append({
            "id": r.id,
            "output_document_id": r.output_document_id,
            "user_id": r.user_id,
            "action": r.action,
            "comment": r.comment,
            "user_name": (r.signer_name or "Client") if r.client_access_id is not None else (u.name if u else ""),
            "signature_text": r.signature_text,
            "signer_name": r.signer_name,
            "signer_email": r.signer_email,
            "signer_ip": r.signer_ip,
            "client_access_id": r.client_access_id,
            "stage": r.stage,
            "created_at": r.created_at,
        })
    return result


@router.post("/outputs/ask-ai", response_model=AskAIOut)
async def ask_ai_on_text(
    payload: AskAIRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Ask AI to improve, expand, or critique selected text from an output document."""
    instruction = payload.instruction or "improve"
    instruction_prompts = {
        "improve": "Improve this text — refine the language, tighten the prose, and make it more deck-ready. Keep the same meaning.",
        "expand": "Expand this text — add more detail, reasoning, and concrete examples. Keep the same tone.",
        "critique": "Critique this text — identify weak logic, generic language, overclaiming, and areas for improvement.",
        "shorten": "Shorten this text — make it more concise while preserving the key points.",
        "translate": "Provide a Chinese translation of this text that is natural and professional, avoiding translationese.",
    }
    system_prompt = instruction_prompts.get(instruction, instruction_prompts["improve"])

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": payload.selected_text},
    ]

    # Use auto routing for a cheap/fast model
    from app.services.model_routing import resolve_model
    router = ModelRouter(db, user)
    available = list(router._get_all_keys().keys())
    provider, model = resolve_model("auto", "auto", "intake", available)

    response = await router.complete(provider, model, messages, temperature=0.4, usage={"agent": "ask_ai"})
    return AskAIOut(response=response)
