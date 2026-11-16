from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.deps import get_current_user, ensure_project_thread
from app.models import ChatMessage, ChatThread, OutputDocument, User
from app.routers.projects import ensure_owner, ensure_editor
from app.schemas import ChatMessageOut, ChatRequest, ChatResponse, ChatThreadCreate, ChatThreadOut
from app.services.model_router import ModelRouter
from app.services.agent_prompts import apply_role_instructions
from app.services.tools import gather_tool_evidence
from app.services.model_routing import classify_turn, resolve_model
from app.services.prompts import build_chat_prompt, get_temperature
from app.services.prompt_overrides import get_active_step_override
from app.services.workflow import workflow_step_label
from app.services.context_retrieval import retrieve_project_context, context_to_prompt_sections
from datetime import datetime, timezone

router = APIRouter(prefix="/projects/{project_id}/chat", tags=["chat"])

@router.get("/threads", response_model=list[ChatThreadOut])
def list_threads(project_id: int, workflow_step: str = "", db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_owner(project_id, db, user)
    q = db.query(ChatThread).filter(ChatThread.project_id == project_id)
    if workflow_step:
        q = q.filter(ChatThread.workflow_step == workflow_step)
    threads = q.order_by(ChatThread.updated_at.desc()).all()
    result = []
    for t in threads:
        msg_count = db.query(ChatMessage).filter(ChatMessage.thread_id == t.id).count()
        result.append(ChatThreadOut(
            id=t.id, project_id=t.project_id, workflow_step=t.workflow_step,
            title=t.title, is_archived=t.is_archived, message_count=msg_count,
            created_at=t.created_at, updated_at=t.updated_at,
        ))
    return result

@router.post("/threads", response_model=ChatThreadOut)
def create_thread(project_id: int, payload: ChatThreadCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_editor(project_id, db, user)
    thread = ChatThread(project_id=project.id, workflow_step=payload.workflow_step, title=payload.title)
    db.add(thread)
    db.commit()
    db.refresh(thread)
    return ChatThreadOut(
        id=thread.id, project_id=thread.project_id, workflow_step=thread.workflow_step,
        title=thread.title, is_archived=thread.is_archived, message_count=0,
        created_at=thread.created_at, updated_at=thread.updated_at,
    )

@router.patch("/threads/{thread_id}")
def update_thread(project_id: int, thread_id: int, payload: dict, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_editor(project_id, db, user)
    thread = db.query(ChatThread).filter(ChatThread.id == thread_id, ChatThread.project_id == project_id).first()
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")
    if "title" in payload:
        thread.title = payload["title"][:255]
    if "is_archived" in payload:
        thread.is_archived = payload["is_archived"]
    thread.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True, "title": thread.title}

@router.delete("/threads/{thread_id}")
def delete_thread(project_id: int, thread_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_editor(project_id, db, user)
    thread = db.query(ChatThread).filter(ChatThread.id == thread_id, ChatThread.project_id == project_id).first()
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")
    db.query(ChatMessage).filter(ChatMessage.thread_id == thread_id).delete()
    db.delete(thread)
    db.commit()
    return {"ok": True}

@router.delete("/threads/{thread_id}/messages")
def clear_thread(project_id: int, thread_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_editor(project_id, db, user)
    thread = ensure_project_thread(project_id, thread_id, db)
    db.query(ChatMessage).filter(ChatMessage.project_id == project_id, ChatMessage.thread_id == thread_id).delete()
    if thread:
        thread.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True}

@router.patch("/threads/{thread_id}/archive")
def archive_thread(project_id: int, thread_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_editor(project_id, db, user)
    thread = db.query(ChatThread).filter(ChatThread.id == thread_id, ChatThread.project_id == project_id).first()
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")
    thread.is_archived = not thread.is_archived
    db.commit()
    return {"ok": True, "is_archived": thread.is_archived}

@router.delete("/brainstorm/messages")
def clear_brainstorm_messages(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_editor(project_id, db, user)
    db.query(ChatMessage).filter(
        ChatMessage.project_id == project_id,
        ChatMessage.agent == "brainstorm",
    ).delete()
    db.commit()
    return {"ok": True}

@router.get("/messages", response_model=list[ChatMessageOut])
def list_messages(project_id: int, thread_id: int | None = None, workflow_step: str = "", limit: int = 0, offset: int = 0, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_owner(project_id, db, user)
    q = db.query(ChatMessage).filter(ChatMessage.project_id == project_id)
    if thread_id is not None:
        q = q.filter(ChatMessage.thread_id == thread_id)
    elif workflow_step:
        q = q.filter(ChatMessage.workflow_step == workflow_step, ChatMessage.agent != "brainstorm")
    if limit > 0:
        # Page backwards from the newest messages, returning each page in
        # reading order so Load earlier can prepend it without reversing time.
        rows = q.order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).limit(limit).offset(offset).all()
        return list(reversed(rows))
    return q.order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc()).all()

@router.post("", response_model=ChatResponse)
async def chat(project_id: int, payload: ChatRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    project = ensure_editor(project_id, db, user)
    ensure_project_thread(project_id, payload.thread_id, db)
    brief = project.brief.content_markdown if project.brief else ""

    ctx = retrieve_project_context(db, project, workflow_step=payload.workflow_step,
                                   thread_id=payload.thread_id, current_message=payload.message)
    full_context = context_to_prompt_sections(ctx)

    db.add(ChatMessage(project_id=project.id, user_id=user.id, role="user", content=payload.message, provider=payload.provider, model=payload.model, agent=payload.agent, workflow_step=payload.workflow_step, thread_id=payload.thread_id))
    db.commit()

    messages = build_chat_prompt(project.name, project.project_type, brief, payload.agent, payload.workflow_step, payload.message, full_context=full_context, chat_history=ctx["chat_history"], step_override=get_active_step_override(db, user.id, payload.workflow_step), step_label=workflow_step_label(project, payload.workflow_step))
    messages = apply_role_instructions(db, user, "conversation_agent", messages)
    temp = get_temperature(payload.workflow_step)
    router = ModelRouter(db, user)
    provider, model = resolve_model(
        payload.provider, payload.model, payload.workflow_step, list(router._get_all_keys()),
        agent=payload.agent, turn=classify_turn(payload.message, has_history=bool(ctx["chat_history"])),
    )
    from app.services.agent_roles import conversation_override
    override = conversation_override(db, user, payload.provider, payload.model, list(router._get_all_keys()))
    if override:
        provider, model = override
    messages, _, _ = await gather_tool_evidence(
        messages, db=db, user=user, project_id=project.id, router=router,
        provider=provider, model=model, workflow_step=payload.workflow_step,
    )
    # complete() bills the provider that actually answered.
    response = await router.complete(
        provider, model, messages, temperature=temp,
        usage={"project_id": project.id, "agent": payload.agent, "workflow_step": payload.workflow_step},
    )
    provider, model = router.last_provider or provider, router.last_model or model

    try:
        db.add(ChatMessage(project_id=project.id, user_id=user.id, role="assistant", content=response, provider=provider, model=model, agent=payload.agent, workflow_step=payload.workflow_step, thread_id=payload.thread_id))
        db.commit()
    except Exception as e:
        import logging
        logging.getLogger("brandstack").error(f"Failed to save assistant message: {e}", exc_info=True)
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to save response: {e}")
    return ChatResponse(response=response, provider=provider, model=model, agent=payload.agent, workflow_step=payload.workflow_step)
