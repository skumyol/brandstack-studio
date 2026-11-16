"""
LangGraph node functions for the BrandStack workflow graph.

Each node receives the GraphState, performs work, and returns a partial
state update. Nodes use get_stream_writer() to emit streaming chunks
to the FastAPI SSE layer.

Phase 1: Generic chat node + intake post-processing (brief extraction).
Future phases will add per-step nodes with tool calling.
"""
from __future__ import annotations

import json
import asyncio
import logging
from datetime import datetime, timezone
from langgraph.config import get_stream_writer

from app.db.session import SessionLocal as _DefaultSessionLocal
from app.models import ChatMessage, ChatThread, ProjectBrief, User, Project
from app.services.context_retrieval import retrieve_project_context, context_to_prompt_sections
from app.services.model_router import ModelRouter
from app.services.model_routing import classify_turn, is_analytical_question, resolve_model
from app.services.output_validator import validate_reply, looks_like_deliverable, CONTENT_GENERATING_STEPS
from app.services.prompts import (
    build_chat_prompt,
    build_brief_generation_prompt,
    build_brainstorm_prompt,
    build_critique_prompt,
    build_automatic_critique_prompt,
    get_brief_fields,
    brief_fields_to_markdown,
    get_temperature,
    parse_critique_scores,
    validate_critique_scores,
)
from app.services.prompt_overrides import get_active_step_override
from app.services.agent_prompts import apply_role_instructions
from app.services.workflow import workflow_step_label
from app.services.tools import gather_tool_evidence
from app.services.hermes_bridge import HermesBridge, HermesDisabledError, HermesError
from app.core.config import get_settings

log = logging.getLogger("brandstack")

# Override hook for tests — set this to a test session factory
test_session_factory = None


def _get_session():
    """Get a DB session. Uses test_session_factory if set (for integration tests)."""
    if test_session_factory is not None:
        return test_session_factory()
    return _DefaultSessionLocal()


async def retrieve_context_node(state: dict) -> dict:
    """Retrieve project context (brief, chat history, outputs, etc.)."""
    db = _get_session()
    try:
        project = db.query(Project).filter(Project.id == state["project_id"]).first()
        if not project:
            return {"context": {}, "context_text": "", "brief": ""}

        brief = project.brief.content_markdown if project.brief else ""

        ctx = retrieve_project_context(
            db, project,
            workflow_step=state["workflow_step"],
            thread_id=state["thread_id"],
            current_message=state.get("user_message", ""),
        )
        context_text = context_to_prompt_sections(ctx)

        return {"context": ctx, "context_text": context_text, "brief": brief}
    finally:
        db.close()


async def save_user_message_node(state: dict) -> dict:
    """Persist the user's message to the database."""
    db = _get_session()
    try:
        db.add(ChatMessage(
            project_id=state["project_id"],
            user_id=state["user_id"],
            role="user",
            content=state["user_message"],
            provider=state["provider"],
            model=state["model"],
            agent=state["agent"],
            workflow_step=state["workflow_step"],
            thread_id=state["thread_id"],
        ))
        # Update thread's updated_at for correct ordering
        thread = db.query(ChatThread).filter(ChatThread.id == state["thread_id"]).first()
        if thread:
            thread.updated_at = datetime.now(timezone.utc)
            # Auto-title: if title is still default, generate from first message
            if thread.title == "New Chat" and state["user_message"]:
                title = state["user_message"][:60].strip()
                if len(state["user_message"]) > 60:
                    title += "..."
                thread.title = title
        db.commit()
        _enqueue_curation(db, state)
        return {}
    finally:
        db.close()


def _enqueue_curation(db, state: dict) -> None:
    """Queue Memory Curator work for material user messages. Never blocks or fails the chat."""
    try:
        from app.services import jobs as jobs_svc
        from app.services import memory_curator
        from app.services.agent_roles import get_role_config
        if state.get("agent") == "brainstorm" or not memory_curator.is_material(state["user_message"]):
            return
        user = db.query(User).filter(User.id == state["user_id"]).first()
        if not user or get_role_config(db, user, "memory_curator").mode == "off":
            return
        last = db.query(ChatMessage).filter(
            ChatMessage.project_id == state["project_id"], ChatMessage.role == "user",
        ).order_by(ChatMessage.id.desc()).first()
        jobs_svc.enqueue(
            db, state["project_id"], "memory.curate",
            {"message": state["user_message"], "message_id": last.id if last else None},
            user_id=state["user_id"], key=f"curate:{last.id}" if last else None,
        )
    except Exception as e:  # noqa: BLE001
        log.warning(f"Could not queue memory curation: {e}")


def _reasoning_progress(writer, interval: float = 1.5):
    """Throttled status events while a reasoning model thinks before writing."""
    import time
    progress = {"chars": 0, "last": 0.0}

    def on_reasoning(text: str) -> None:
        progress["chars"] += len(text)
        now = time.monotonic()
        if now - progress["last"] >= interval:
            progress["last"] = now
            words = max(1, progress["chars"] // 6)
            writer({"type": "status", "message": f"Thinking it through… ({words:,} words of reasoning so far)"})

    return on_reasoning


def _provider_metadata(writer, agent):
    return lambda provider, model: writer({'type': 'metadata', 'provider': provider, 'model': model, 'agent': agent})


async def chat_node(state: dict) -> dict:
    """Generate the assistant response by streaming from the model router.

    Supports tool calling: first does a non-streaming call with tool definitions.
    If the model requests tools, executes them and appends results, then re-calls.
    After tool calls are resolved (or if none), streams the final response.

    Uses get_stream_writer() to emit chunks for real-time SSE streaming.
    Saves the complete assistant message to the database.
    """
    writer = get_stream_writer()
    db = _get_session()
    try:
        project = db.query(Project).filter(Project.id == state["project_id"]).first()
        if not project:
            writer({"type": "error", "error": "Project not found"})
            return {"response": ""}

        user = db.query(User).filter(User.id == state["user_id"]).first()
        if not user:
            writer({"type": "error", "error": "User not found"})
            return {"response": ""}

        ctx = state.get("context", {})
        chat_history = ctx.get("chat_history", [])

        messages = build_chat_prompt(
            project.name,
            project.project_type,
            state.get("brief", ""),
            state["agent"],
            state["workflow_step"],
            state["user_message"],
            full_context=state.get("context_text", ""),
            step_override=get_active_step_override(db, state.get("user_id"), state["workflow_step"]),
            step_label=workflow_step_label(project, state["workflow_step"]),
            chat_history=chat_history,
        )
        messages = apply_role_instructions(db, user, "conversation_agent", messages)

        # Resolve provider/model (supports "auto" routing)
        available_providers = list(ModelRouter(db, user)._get_all_keys().keys())
        turn = classify_turn(state["user_message"], has_history=bool((state.get("context") or {}).get("chat_history")))
        resolved_provider, resolved_model = resolve_model(
            state["provider"], state["model"], state["workflow_step"], available_providers,
            agent=state["agent"], turn=turn,
        )
        from app.services.agent_roles import conversation_override
        override = conversation_override(db, user, state["provider"], state["model"], available_providers) \
            if state["agent"] != "hermes" else None
        if override:
            resolved_provider, resolved_model = override
        writer({"type": "metadata", "provider": resolved_provider, "model": resolved_model, "agent": state["agent"]})

        router = ModelRouter(db, user)
        temp = get_temperature(state["workflow_step"])
        on_reasoning = _reasoning_progress(writer)

        # Tool-only planning stays separate from the streamed deliverable.
        stream_messages, tool_results_log, tool_rounds = await gather_tool_evidence(
            messages, db=db, user=user, project_id=project.id, router=router,
            provider=resolved_provider, model=resolved_model, workflow_step=state["workflow_step"], emit=writer,
        )

        # ─── Stream the final response ──────────────────────────────
        full_response = []
        async for chunk in router.stream(
            resolved_provider, resolved_model, stream_messages, temperature=temp, on_reasoning=on_reasoning,
            on_provider=_provider_metadata(writer, state['agent']),
        ):
            full_response.append(chunk)
            writer({"type": "chunk", "text": chunk})

        complete_text = "".join(full_response)
        resolved_provider = router.last_provider or resolved_provider
        resolved_model = router.last_model or resolved_model

        # Validate output for content-generating steps
        try:
            validation = validate_reply(state["workflow_step"], complete_text, project.project_type, user_message=state["user_message"])
            if validation.errors or validation.warnings or validation.missing_sections:
                writer({"type": "validation", "validation": validation.to_dict()})
        except Exception as e:
            log.warning(f"Output validation failed: {e}")

        # Record usage
        try:
            router.record_llm_usage(
                resolved_provider, resolved_model, stream_messages, complete_text,
                project_id=state["project_id"],
                agent=state["agent"],
                workflow_step=state["workflow_step"],
            )
        except Exception as e:
            log.warning(f"Usage recording failed: {e}")
            db.rollback()

        # Save assistant message
        db.add(ChatMessage(
            project_id=state["project_id"],
            user_id=state["user_id"],
            role="assistant",
            content=complete_text,
            provider=resolved_provider,
            model=resolved_model,
            agent=state["agent"],
            workflow_step=state["workflow_step"],
            thread_id=state["thread_id"],
        ))
        # Update thread's updated_at for correct ordering
        thread = db.query(ChatThread).filter(ChatThread.id == state["thread_id"]).first()
        if thread:
            thread.updated_at = datetime.now(timezone.utc)
        db.commit()

        return {
            "response": complete_text,
            "tool_results": tool_results_log if tool_results_log else None,
            "tool_iterations": tool_rounds,
        }
    except Exception as e:
        log.error(f"Chat node error: {e}")
        writer({"type": "error", "error": str(e)})
        return {"response": ""}
    finally:
        db.close()


async def intake_post_node(state: dict) -> dict:
    """Post-processing for intake step: auto-extract brief fields from chat.

    Only fills empty fields — doesn't overwrite user-edited values.
    """
    db = _get_session()
    try:
        user = db.query(User).filter(User.id == state["user_id"]).first()
        if not user:
            return {"brief_updated": False}

        available_providers = list(ModelRouter(db, user)._get_all_keys().keys())
        resolved_provider, resolved_model = resolve_model(
            state["provider"], state["model"], "intake", available_providers
        )
        updated = await _auto_extract_brief(
            db, user, state["project_id"],
            resolved_provider, resolved_model,
        )
        if updated:
            # Keep canonical knowledge in step with brief fields the legacy extractor filled.
            from app.services.knowledge import backfill_from_brief
            project = db.query(Project).filter(Project.id == state["project_id"]).first()
            if project:
                backfill_from_brief(db, project)
        return {"brief_updated": updated}
    except Exception as e:
        log.warning(f"Intake post-processing failed: {e}")
        return {"brief_updated": False}
    finally:
        db.close()


async def _auto_extract_brief(db, user, project_id: int, provider: str, model: str) -> bool:
    """Extract brief fields from chat conversation. Only fills empty fields."""
    proj = db.query(Project).filter(Project.id == project_id).first()
    if not proj:
        return False

    chat_rows = db.query(ChatMessage).filter(
        ChatMessage.project_id == project_id,
        ChatMessage.agent != "brainstorm",
    ).order_by(ChatMessage.created_at.desc()).limit(20).all()
    chat_rows.reverse()
    chat_history = [{"role": r.role, "content": r.content} for r in chat_rows]

    if len(chat_history) < 2:
        return False

    existing_fields = {}
    if proj.brief and proj.brief.content_json:
        try:
            parsed = json.loads(proj.brief.content_json) if isinstance(proj.brief.content_json, str) else proj.brief.content_json
            existing_fields = parsed.get("fields", {})
        except Exception:
            pass

    all_field_keys = set()
    for section in get_brief_fields(proj.project_type):
        for f in section["fields"]:
            all_field_keys.add(f["key"])

    empty_keys = [k for k in all_field_keys if not existing_fields.get(k, "").strip()]
    if not empty_keys:
        return False

    messages = build_brief_generation_prompt(
        proj.name, proj.project_type, proj.market or "",
        proj.client_name or "", proj.operator_name or "",
        chat_history, existing_fields,
    )

    # Use JSON mode for providers that support it (OpenAI, DeepSeek, Qwen)
    json_providers = {"openai", "deepseek", "qwen", "openrouter"}
    response_format = {"type": "json_object"} if provider in json_providers else None

    raw = await ModelRouter(db, user).complete(
        provider, model, messages,
        temperature=0.2,
        response_format=response_format,
        usage={"project_id": proj.id, "agent": "brief_extraction", "workflow_step": "intake"},
    )

    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

    try:
        generated = json.loads(cleaned)
    except Exception:
        return False

    generated = {k: v for k, v in generated.items() if k in all_field_keys and v and isinstance(v, str) and v.strip()}

    new_fields = {**existing_fields}
    changed = False
    for k, v in generated.items():
        if not new_fields.get(k, "").strip():
            new_fields[k] = v
            changed = True

    if not changed:
        return False

    brief = proj.brief or ProjectBrief(project_id=proj.id)
    # Snapshot old version before auto-extract update
    if brief.id and brief.content_markdown:
        from app.models import BriefVersion
        db.add(BriefVersion(
            brief_id=brief.id,
            project_id=proj.id,
            version=brief.version,
            content_markdown=brief.content_markdown,
            content_json=brief.content_json,
            source="auto_extract",
        ))
    brief.content_json = json.dumps({"fields": new_fields})
    brief.content_markdown = brief_fields_to_markdown(new_fields, proj.project_type)
    brief.version += 1
    brief.updated_at = datetime.now(timezone.utc)
    db.add(brief)
    db.commit()

    log.info(f"Auto-extracted brief fields: {list(generated.keys())}")
    return True


def should_run_intake_post(state: dict) -> str:
    """Conditional edge: route to intake_post if workflow_step is intake, else END."""
    if state.get("workflow_step") == "intake":
        return "intake_post"
    return "END"


async def critique_node(state: dict) -> dict:
    """Run a self-critique on the chat response for content-generating steps.

    Scores the response on 8 dimensions and emits a critique event.
    If any score is "weak", the conditional edge will route to regenerate.
    """
    writer = get_stream_writer()
    db = _get_session()
    try:
        response = state.get("response", "")
        if not response.strip():
            return {"critique_scores": {}, "critique_content": ""}

        project = db.query(Project).filter(Project.id == state["project_id"]).first()
        if not project:
            return {"critique_scores": {}, "critique_content": ""}

        user = db.query(User).filter(User.id == state["user_id"]).first()
        if not user:
            return {"critique_scores": {}, "critique_content": ""}

        writer({"type": "status", "message": "Reviewing the draft against the quality bar…"})
        context = project.brief.content_markdown if project.brief else project.name
        messages = build_automatic_critique_prompt(response, context)
        messages = apply_role_instructions(db, user, "strategy_critic", messages)

        available_providers = list(ModelRouter(db, user)._get_all_keys().keys())
        # Automatic self-critique is a scoring pass: use the fast tier so the
        # strategist isn't kept waiting after the answer has finished.
        resolved_provider, resolved_model = resolve_model(
            state["provider"], state["model"], "critique", available_providers, turn="quick",
        )

        critique_text = await asyncio.wait_for(ModelRouter(db, user).complete(
            resolved_provider, resolved_model, messages,
            temperature=get_temperature("critique"),
            usage={"project_id": state["project_id"], "agent": "red_team_critic", "workflow_step": "critique"},
            max_tokens=1600, reasoning_effort='low',
        ), timeout=get_settings().auto_critique_timeout_sec)

        scores = parse_critique_scores(critique_text)
        if validate_critique_scores(scores):
            note = 'Automatic review returned incomplete scores. The draft is preserved; request a separate critique before sharing it.'
            writer({'type': 'critique', 'status': 'invalid', 'scores': {}, 'critique': note})
            return {'critique_scores': {}, 'critique_content': note}

        writer({"type": "critique", "scores": scores, "critique": critique_text})

        return {"critique_scores": scores, "critique_content": critique_text}
    except asyncio.TimeoutError:
        log.warning('Automatic draft review exceeded its time budget')
        writer({'type': 'status', 'message': 'Draft ready. Automatic review timed out; you can request a critique separately.'})
        writer({'type': 'critique', 'status': 'timed_out', 'scores': {}, 'critique': 'Automatic review timed out. This draft has not received a complete review; request a separate critique before sharing it.'})
        return {'critique_scores': {}, 'critique_content': ''}
    except Exception as e:
        log.warning(f"Self-critique node failed: {e}")
        writer({'type': 'critique', 'status': 'failed', 'scores': {}, 'critique': 'Automatic review could not be completed. The draft is preserved; request a separate critique before sharing it.'})
        return {"critique_scores": {}, "critique_content": ""}
    finally:
        db.close()


def should_run_critique(state: dict) -> str:
    """Conditional edge: run critique for content-generating steps, skip otherwise."""
    step = state.get("workflow_step", "")
    if is_analytical_question(state.get('user_message', '')):
        return 'END'
    if step in CONTENT_GENERATING_STEPS:
        response = state.get("response")
        if response is not None and not looks_like_deliverable(response, step):
            return "END"
        return "critique"
    return "END"


def should_regenerate(state: dict) -> str:
    """Conditional edge: regenerate if any critique score is 'weak' and not already regenerated."""
    if state.get("regenerated", False):
        return "END"

    scores = state.get("critique_scores", {})
    if not scores:
        return "END"

    has_weak = any(v == "weak" for v in scores.values())
    return "regenerate" if has_weak else "END"


async def regenerate_node(state: dict) -> dict:
    """Regenerate the response with critique feedback appended to the prompt.

    Only runs once — the regenerated flag prevents infinite loops.
    """
    writer = get_stream_writer()
    db = _get_session()
    try:
        project = db.query(Project).filter(Project.id == state["project_id"]).first()
        if not project:
            return {"response": state.get("response", ""), "regenerated": True}

        user = db.query(User).filter(User.id == state["user_id"]).first()
        if not user:
            return {"response": state.get("response", ""), "regenerated": True}

        ctx = state.get("context", {})
        chat_history = ctx.get("chat_history", [])

        original_messages = build_chat_prompt(
            project.name,
            project.project_type,
            state.get("brief", ""),
            state["agent"],
            state["workflow_step"],
            state["user_message"],
            full_context=state.get("context_text", ""),
            step_override=get_active_step_override(db, state.get("user_id"), state["workflow_step"]),
            step_label=workflow_step_label(project, state["workflow_step"]),
            chat_history=chat_history,
        )
        original_messages = apply_role_instructions(db, user, "conversation_agent", original_messages)

        # Append critique feedback to the last user message
        critique_feedback = (
            "\n\n---\n\n**Self-Critique Feedback (improve your previous response):**\n"
            + state.get("critique_content", "")[:3000]
        )
        if original_messages and original_messages[-1]["role"] == "user":
            original_messages[-1]["content"] += critique_feedback

        available_providers = list(ModelRouter(db, user)._get_all_keys().keys())
        resolved_provider, resolved_model = resolve_model(
            state["provider"], state["model"], state["workflow_step"], available_providers,
            agent=state["agent"],
        )

        writer({"type": "regenerate", "message": "Improving response based on self-critique..."})

        full_response = []
        temp = get_temperature(state["workflow_step"])
        router = ModelRouter(db, user)
        async for chunk in router.stream(
            resolved_provider, resolved_model, original_messages, temperature=temp,
            on_reasoning=_reasoning_progress(writer),
            on_provider=_provider_metadata(writer, state['agent']),
        ):
            full_response.append(chunk)
            writer({"type": "chunk", "text": chunk})

        complete_text = "".join(full_response)
        resolved_provider = router.last_provider or resolved_provider
        resolved_model = router.last_model or resolved_model

        try:
            router.record_llm_usage(
                resolved_provider, resolved_model, original_messages, complete_text,
                project_id=state["project_id"],
                agent=state["agent"],
                workflow_step=state["workflow_step"],
            )
        except Exception as e:
            log.warning(f"Usage recording failed: {e}")
            db.rollback()

        # Update the assistant message in DB
        thread_id = state["thread_id"]
        query = db.query(ChatMessage).filter(
            ChatMessage.project_id == state["project_id"],
            ChatMessage.role == "assistant",
        )
        if thread_id is not None:
            query = query.filter(ChatMessage.thread_id == thread_id)
        else:
            query = query.filter(ChatMessage.thread_id.is_(None))
        existing = query.order_by(ChatMessage.created_at.desc()).first()

        if existing:
            existing.content = complete_text
            existing.provider = resolved_provider
            existing.model = resolved_model
            db.commit()

        return {"response": complete_text, "regenerated": True}
    except Exception as e:
        log.error(f"Regenerate node error: {e}")
        if state.get('response'):
            writer({'type': 'regenerate_failed', 'message': 'Automatic revision did not finish. The original draft is kept.'})
        else:
            writer({'type': 'error', 'error': str(e)})
        return {"response": state.get("response", ""), "regenerated": True}
    finally:
        db.close()


async def brainstorm_node(state: dict) -> dict:
    """Generate brainstorm response by streaming from the model router.

    Uses build_brainstorm_prompt() instead of build_chat_prompt().
    Saves messages with agent='brainstorm', workflow_step='brainstorm'.
    No intake_post, no critique, no validation — brainstorm is freeform.
    """
    writer = get_stream_writer()
    db = _get_session()
    try:
        project = db.query(Project).filter(Project.id == state["project_id"]).first()
        if not project:
            writer({"type": "error", "error": "Project not found"})
            return {"response": ""}

        user = db.query(User).filter(User.id == state["user_id"]).first()
        if not user:
            writer({"type": "error", "error": "User not found"})
            return {"response": ""}

        # Fetch brainstorm history (most recent 12 messages, chronological)
        brainstorm_rows = db.query(ChatMessage).filter(
            ChatMessage.project_id == project.id,
            ChatMessage.agent == "brainstorm",
        ).order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).limit(12).all()
        brainstorm_rows.reverse()
        brainstorm_history = [{"role": r.role, "content": r.content} for r in brainstorm_rows]
        # The current user turn may already be persisted; don't send it twice.
        if (brainstorm_history and brainstorm_history[-1]["role"] == "user"
                and brainstorm_history[-1]["content"] == state["user_message"]):
            brainstorm_history.pop()

        messages = build_brainstorm_prompt(
            project.name, project.project_type, state["user_message"], brainstorm_history
        )
        messages = apply_role_instructions(db, user, "conversation_agent", messages)

        available_providers = list(ModelRouter(db, user)._get_all_keys().keys())
        resolved_provider, resolved_model = resolve_model(
            state["provider"], state["model"], "brainstorm", available_providers
        )
        writer({"type": "metadata", "provider": resolved_provider, "model": resolved_model, "agent": state["agent"]})

        full_response = []
        temp = get_temperature("brainstorm")
        router = ModelRouter(db, user)
        async for chunk in router.stream(
            resolved_provider, resolved_model, messages, temperature=temp,
            on_provider=_provider_metadata(writer, state['agent']),
        ):
            full_response.append(chunk)
            writer({"type": "chunk", "text": chunk})

        complete_text = "".join(full_response)
        resolved_provider = router.last_provider or resolved_provider
        resolved_model = router.last_model or resolved_model

        # Record usage
        try:
            router.record_llm_usage(
                resolved_provider, resolved_model, messages, complete_text,
                project_id=state["project_id"],
                agent="brainstorm",
                workflow_step="brainstorm",
            )
        except Exception as e:
            log.warning(f"Usage recording failed: {e}")
            db.rollback()

        # Save assistant message
        db.add(ChatMessage(
            project_id=state["project_id"],
            user_id=state["user_id"],
            role="assistant",
            content=complete_text,
            provider=resolved_provider,
            model=resolved_model,
            agent="brainstorm",
            workflow_step="brainstorm",
            thread_id=state.get("thread_id"),
        ))
        db.commit()

        return {"response": complete_text}
    except Exception as e:
        log.error(f"Brainstorm node error: {e}")
        writer({"type": "error", "error": str(e)})
        return {"response": ""}
    finally:
        db.close()


async def multimodal_node(state: dict) -> dict:
    """Generate multimodal response with image/PDF attachments.

    Uses build_chat_prompt() for the prompt, then stream_multimodal() for
    the model call. Saves messages with the actual workflow step and agent.
    """
    writer = get_stream_writer()
    db = _get_session()
    try:
        project = db.query(Project).filter(Project.id == state["project_id"]).first()
        if not project:
            writer({"type": "error", "error": "Project not found"})
            return {"response": ""}

        user = db.query(User).filter(User.id == state["user_id"]).first()
        if not user:
            writer({"type": "error", "error": "User not found"})
            return {"response": ""}

        ctx = state.get("context", {})
        chat_history = ctx.get("chat_history", [])

        user_message = state["user_message"] or "Please analyze the attached files and provide insights."

        messages = build_chat_prompt(
            project.name,
            project.project_type,
            state.get("brief", ""),
            state["agent"],
            state["workflow_step"],
            user_message,
            full_context=state.get("context_text", ""),
            step_override=get_active_step_override(db, state.get("user_id"), state["workflow_step"]),
            step_label=workflow_step_label(project, state["workflow_step"]),
            chat_history=chat_history,
        )
        messages = apply_role_instructions(db, user, "conversation_agent", messages)

        available_providers = list(ModelRouter(db, user)._get_all_keys().keys())
        resolved_provider, resolved_model = resolve_model(
            state["provider"], state["model"], state["workflow_step"], available_providers
        )
        attachments = state.get("attachments") or []
        if any(str(att.get("mime_type", "")).startswith("image/") for att in attachments):
            # The default text model can't see images; use the Qwen multimodal model.
            from app.services.tools import vision_model_for
            resolved_provider, resolved_model = vision_model_for(resolved_provider, resolved_model, ModelRouter(db, user))
        writer({"type": "metadata", "provider": resolved_provider, "model": resolved_model, "agent": state["agent"]})

        full_response = []
        temp = get_temperature(state["workflow_step"])
        router = ModelRouter(db, user)
        async for chunk in router.stream_multimodal(
            resolved_provider, resolved_model, messages, attachments, temperature=temp,
            on_provider=_provider_metadata(writer, state['agent']),
        ):
            full_response.append(chunk)
            writer({"type": "chunk", "text": chunk})

        complete_text = "".join(full_response)
        resolved_provider = router.last_provider or resolved_provider
        resolved_model = router.last_model or resolved_model

        # Validate output for content-generating steps
        try:
            validation = validate_reply(state["workflow_step"], complete_text, project.project_type)
            if validation.errors or validation.warnings or validation.missing_sections:
                writer({"type": "validation", "validation": validation.to_dict()})
        except Exception as e:
            log.warning(f"Output validation failed: {e}")

        # Record usage
        try:
            router.record_llm_usage(
                resolved_provider, resolved_model, messages, complete_text,
                project_id=state["project_id"],
                agent=state["agent"],
                workflow_step=state["workflow_step"],
            )
        except Exception as e:
            log.warning(f"Usage recording failed: {e}")
            db.rollback()

        # Save assistant message
        db.add(ChatMessage(
            project_id=state["project_id"],
            user_id=state["user_id"],
            role="assistant",
            content=complete_text,
            provider=resolved_provider,
            model=resolved_model,
            agent=state["agent"],
            workflow_step=state["workflow_step"],
            thread_id=state["thread_id"],
        ))
        # Update thread's updated_at
        thread = db.query(ChatThread).filter(ChatThread.id == state["thread_id"]).first()
        if thread:
            thread.updated_at = datetime.now(timezone.utc)
        db.commit()

        return {"response": complete_text}
    except Exception as e:
        log.error(f"Multimodal node error: {e}")
        writer({"type": "error", "error": str(e)})
        return {"response": ""}
    finally:
        db.close()


def should_route_to_hermes(state: dict) -> str:
    """Conditional edge: route to hermes_node or chat_node based on agent."""
    if state.get("agent") == "hermes" and get_settings().hermes_enabled:
        return "hermes"
    return "chat"


async def hermes_node(state: dict) -> dict:
    """Route chat to Hermes generalist agent via HermesBridge.

    Falls back to chat_node if Hermes is disabled or fails.
    """
    writer = get_stream_writer()
    settings = get_settings()

    if not settings.hermes_enabled:
        log.info("Hermes disabled, falling back to chat_node")
        return await chat_node(state)

    db = _get_session()
    try:
        project = db.query(Project).filter(Project.id == state["project_id"]).first()
        if not project:
            writer({"type": "error", "error": "Project not found"})
            return {"response": ""}

        user = db.query(User).filter(User.id == state["user_id"]).first()
        if not user:
            writer({"type": "error", "error": "User not found"})
            return {"response": ""}

        ctx = state.get("context", {})
        chat_history = ctx.get("chat_history", [])
        messages = build_chat_prompt(
            project.name,
            project.project_type,
            state.get("brief", ""),
            state["agent"],
            state["workflow_step"],
            state["user_message"],
            full_context=state.get("context_text", ""),
            step_override=get_active_step_override(db, state.get("user_id"), state["workflow_step"]),
            step_label=workflow_step_label(project, state["workflow_step"]),
            chat_history=chat_history,
        )
        messages = apply_role_instructions(db, user, "conversation_agent", messages)

        prompt_parts = []
        for msg in messages:
            role = msg["role"]
            content = msg["content"]
            prompt_parts.append(f"[{role}]\n{content}")
        prompt = "\n\n".join(prompt_parts)

        bridge = HermesBridge(
            settings, state["user_id"], state["project_id"],
            db=db,
            provider=state.get("provider", ""),
            model=state.get("model", ""),
        )

        try:
            full_response = []
            async for chunk in bridge.run(prompt):
                full_response.append(chunk)
                writer({"type": "chunk", "text": chunk})

            complete_text = "".join(full_response)

            try:
                validation = validate_reply(state["workflow_step"], complete_text, project.project_type)
                if validation.errors or validation.warnings or validation.missing_sections:
                    writer({"type": "validation", "validation": validation.to_dict()})
            except Exception as e:
                log.warning(f"Output validation failed: {e}")

            try:
                router = ModelRouter(db, user)
                router.record_llm_usage(
                    "hermes", "hermes-general", messages, complete_text,
                    project_id=state["project_id"],
                    agent=state["agent"],
                    workflow_step=state["workflow_step"],
                )
            except Exception as e:
                log.warning(f"Usage recording failed: {e}")
                db.rollback()

            db.add(ChatMessage(
                project_id=state["project_id"],
                user_id=state["user_id"],
                role="assistant",
                content=complete_text,
                provider="hermes",
                model="hermes-general",
                agent=state["agent"],
                workflow_step=state["workflow_step"],
                thread_id=state["thread_id"],
            ))
            thread = db.query(ChatThread).filter(ChatThread.id == state["thread_id"]).first()
            if thread:
                thread.updated_at = datetime.now(timezone.utc)
            db.commit()

            return {"response": complete_text}

        except HermesDisabledError:
            log.info("Hermes disabled during run, falling back to chat_node")
            return await chat_node(state)
        except HermesError as e:
            log.error(f"Hermes error, falling back to chat_node: {e}")
            writer({"type": "error", "error": f"Hermes error: {e}. Falling back to specialist agent."})
            return await chat_node(state)

    except Exception as e:
        log.error(f"Hermes node error: {e}")
        writer({"type": "error", "error": str(e)})
        return {"response": ""}
    finally:
        db.close()
