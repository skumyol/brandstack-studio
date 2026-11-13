"""
Streaming chat endpoint using Server-Sent Events (SSE).

All three streaming endpoints (/stream, /brainstorm/stream, /multimodal/stream)
now use LangGraph workflow graphs for orchestration.
"""
import json
import logging
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.deps import get_current_user, ensure_project_thread
from app.models import User
from app.routers.projects import ensure_owner, ensure_editor
from app.schemas import ChatRequest, MultimodalChatRequest
from app.services.workflow_graph import get_workflow_graph, get_brainstorm_graph, get_multimodal_graph

log = logging.getLogger("brandstack")

router = APIRouter(prefix="/projects/{project_id}/chat", tags=["chat"])


@router.post("/stream")
async def chat_stream(
    project_id: int,
    payload: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """Stream chat responses using Server-Sent Events via the LangGraph workflow graph."""
    ensure_editor(project_id, db, user)
    ensure_project_thread(project_id, payload.thread_id, db)

    # Build initial graph state
    initial_state = {
        "project_id": project_id,
        "user_id": user.id,
        "workflow_step": payload.workflow_step,
        "agent": payload.agent,
        "provider": payload.provider,
        "model": payload.model,
        "thread_id": payload.thread_id,
        "user_message": payload.message,
        "messages": [],
        "context": {},
        "context_text": "",
        "brief": "",
        "response": "",
        "brief_updated": False,
        "attachments": None,
        "critique_scores": None,
        "critique_content": "",
        "regenerated": False,
    }

    async def event_generator():
        """Generate SSE events from the LangGraph custom stream."""
        # Send metadata event
        yield f"event: metadata\ndata: {json.dumps({'provider': payload.provider, 'model': payload.model, 'agent': payload.agent, 'workflow_step': payload.workflow_step})}\n\n"

        try:
            # Stream with both "custom" (get_stream_writer events) and "values" (state snapshots)
            # This runs the graph exactly once and gives us both chunks and the final state
            # Pass thread_id config for checkpointer state persistence
            config = {"configurable": {"thread_id": str(payload.thread_id or f"proj-{project_id}-default")}}
            final_state = None
            async for mode, data in get_workflow_graph().astream(
                initial_state,
                config=config,
                stream_mode=["custom", "values"],
            ):
                if mode == "custom":
                    event_type = data.get("type")
                    if event_type == "metadata":
                        yield f"event: metadata\ndata: {json.dumps(data)}\n\n"
                    elif event_type == "chunk":
                        yield f"event: chunk\ndata: {json.dumps({'text': data['text']})}\n\n"
                    elif event_type == "error":
                        yield f"event: error\ndata: {json.dumps({'error': data['error']})}\n\n"
                    elif event_type == "validation":
                        yield f"event: validation\ndata: {json.dumps(data['validation'])}\n\n"
                    elif event_type == "critique":
                        yield f"event: critique\ndata: {json.dumps({'scores': data.get('scores', {}), 'critique': data.get('critique', ''), 'status': data.get('status', 'complete')})}\n\n"
                    elif event_type == "regenerate":
                        yield f"event: regenerate\ndata: {json.dumps({'message': data.get('message', '')})}\n\n"
                    elif event_type == 'regenerate_failed':
                        yield f"event: regenerate_failed\ndata: {json.dumps({'message': data.get('message', '')})}\n\n"
                    elif event_type == "tool_call":
                        yield f"event: tool_call\ndata: {json.dumps({'tool': data.get('tool', ''), 'args': data.get('args', {})})}\n\n"
                    elif event_type == "tool_result":
                        yield f"event: tool_result\ndata: {json.dumps({'tool': data.get('tool', ''), 'result': data.get('result', '')})}\n\n"
                    elif event_type == "status":
                        yield f"event: status\ndata: {json.dumps({'message': data.get('message', '')})}\n\n"
                elif mode == "values":
                    final_state = data

            # A graph error has already emitted an error event. Never turn an
            # empty failed answer into a successful completion.
            if not (final_state or {}).get('response'):
                return
            # Send done event with final state
            done_data = {"full_response": (final_state or {}).get("response", "")}
            if (final_state or {}).get("brief_updated"):
                done_data["brief_updated"] = True
            yield f"event: done\ndata: {json.dumps(done_data)}\n\n"

        except Exception as e:
            log.error(f"Graph streaming error: {e}")
            yield f"event: error\ndata: {json.dumps({'error': str(e)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/brainstorm/stream")
async def brainstorm_stream(
    project_id: int,
    payload: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):
    """Stream brainstorm responses using SSE via LangGraph brainstorm graph."""
    ensure_editor(project_id, db, user)
    ensure_project_thread(project_id, payload.thread_id, db)

    initial_state = {
        "project_id": project_id,
        "user_id": user.id,
        "workflow_step": "brainstorm",
        "agent": "brainstorm",
        "provider": payload.provider,
        "model": payload.model,
        "thread_id": payload.thread_id,
        "user_message": payload.message,
        "messages": [],
        "context": {},
        "context_text": "",
        "brief": "",
        "response": "",
        "brief_updated": False,
        "attachments": None,
        "critique_scores": None,
        "critique_content": "",
        "regenerated": False,
    }

    async def event_generator():
        yield f"event: metadata\ndata: {json.dumps({'provider': payload.provider, 'model': payload.model})}\n\n"

        try:
            config = {"configurable": {"thread_id": str(payload.thread_id or f"proj-{project_id}-brainstorm")}}
            final_state = None
            async for mode, data in get_brainstorm_graph().astream(
                initial_state,
                config=config,
                stream_mode=["custom", "values"],
            ):
                if mode == "custom":
                    event_type = data.get("type")
                    if event_type == "metadata":
                        yield f"event: metadata\ndata: {json.dumps(data)}\n\n"
                    elif event_type == "chunk":
                        yield f"event: chunk\ndata: {json.dumps({'text': data['text']})}\n\n"
                    elif event_type == "error":
                        yield f"event: error\ndata: {json.dumps({'error': data['error']})}\n\n"
                elif mode == "values":
                    final_state = data

            if not (final_state or {}).get('response'):
                return
            done_data = {"full_response": (final_state or {}).get("response", "")}
            yield f"event: done\ndata: {json.dumps(done_data)}\n\n"

        except Exception as e:
            log.error(f"Brainstorm graph streaming error: {e}")
            yield f"event: error\ndata: {json.dumps({'error': str(e)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/multimodal/stream")
async def multimodal_stream(
    project_id: int,
    payload: MultimodalChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Stream chat responses with multimodal attachments via LangGraph multimodal graph."""
    ensure_editor(project_id, db, user)
    ensure_project_thread(project_id, payload.thread_id, db)

    # Build a display message that includes attachment info
    display_msg = payload.message
    if payload.attachments:
        att_names = [f"[{a.type}: {a.mime_type}]" for a in payload.attachments]
        display_msg = f"{payload.message}\n\nAttachments: {', '.join(att_names)}" if payload.message else f"Attachments: {', '.join(att_names)}"

    attachments_data = [
        {"type": a.type, "mime_type": a.mime_type, "data": a.data}
        for a in payload.attachments
    ]

    initial_state = {
        "project_id": project_id,
        "user_id": user.id,
        "workflow_step": payload.workflow_step,
        "agent": payload.agent,
        "provider": payload.provider,
        "model": payload.model,
        "thread_id": payload.thread_id,
        "user_message": display_msg,
        "messages": [],
        "context": {},
        "context_text": "",
        "brief": "",
        "response": "",
        "brief_updated": False,
        "attachments": attachments_data,
        "critique_scores": None,
        "critique_content": "",
        "regenerated": False,
    }

    async def event_generator():
        yield f"event: metadata\ndata: {json.dumps({'provider': payload.provider, 'model': payload.model, 'agent': payload.agent, 'workflow_step': payload.workflow_step, 'attachments': len(payload.attachments)})}\n\n"

        try:
            config = {"configurable": {"thread_id": str(payload.thread_id or f"proj-{project_id}-multimodal")}}
            final_state = None
            async for mode, data in get_multimodal_graph().astream(
                initial_state,
                config=config,
                stream_mode=["custom", "values"],
            ):
                if mode == "custom":
                    event_type = data.get("type")
                    if event_type == "metadata":
                        yield f"event: metadata\ndata: {json.dumps(data)}\n\n"
                    elif event_type == "chunk":
                        yield f"event: chunk\ndata: {json.dumps({'text': data['text']})}\n\n"
                    elif event_type == "error":
                        yield f"event: error\ndata: {json.dumps({'error': data['error']})}\n\n"
                    elif event_type == "validation":
                        yield f"event: validation\ndata: {json.dumps(data['validation'])}\n\n"
                elif mode == "values":
                    final_state = data

            if not (final_state or {}).get('response'):
                return
            done_data = {"full_response": (final_state or {}).get("response", "")}
            yield f"event: done\ndata: {json.dumps(done_data)}\n\n"

        except Exception as e:
            log.error(f"Multimodal graph streaming error: {e}")
            yield f"event: error\ndata: {json.dumps({'error': str(e)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/stream/resume")
async def resume_stream(
    project_id: int,
    thread_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Resume a dropped SSE stream from the last checkpoint.

    Uses the LangGraph checkpointer to retrieve the latest state for the
    given thread_id and streams any remaining chunks. If the graph already
    completed, returns the final state as a done event.
    """
    ensure_editor(project_id, db, user)
    config = {"configurable": {"thread_id": str(thread_id)}}

    async def event_generator():
        try:
            state = await get_workflow_graph().aget_state(config)
            if not state or not state.values:
                yield f"event: error\ndata: {json.dumps({'error': 'No checkpoint found for thread_id'})}\n\n"
                return

            # Check the persisted state, not just the project in the URL. Raw
            # checkpoint IDs are client supplied and may refer to another
            # project or a different user's provider credentials.
            if state.values.get("project_id") != project_id or state.values.get("user_id") != user.id:
                yield f"event: error\ndata: {json.dumps({'error': 'No checkpoint found for this project and user'})}\n\n"
                return

            if not state.next and not state.values.get('response'):
                yield f"event: error\ndata: {json.dumps({'error': 'This response did not finish. Please retry the message.'})}\n\n"
                return

            if state.next:
                # Graph is still running — resume streaming
                final_state = None
                async for mode, data in get_workflow_graph().astream(
                    None,
                    config=config,
                    stream_mode=["custom", "values"],
                ):
                    if mode == "custom":
                        event_type = data.get("type")
                        if event_type == "metadata":
                            yield f"event: metadata\ndata: {json.dumps(data)}\n\n"
                        elif event_type == "chunk":
                            yield f"event: chunk\ndata: {json.dumps({'text': data['text']})}\n\n"
                        elif event_type == "error":
                            yield f"event: error\ndata: {json.dumps({'error': data['error']})}\n\n"
                        elif event_type == "validation":
                            yield f"event: validation\ndata: {json.dumps(data['validation'])}\n\n"
                        elif event_type == "critique":
                            yield f"event: critique\ndata: {json.dumps({'scores': data.get('scores', {}), 'critique': data.get('critique', ''), 'status': data.get('status', 'complete')})}\n\n"
                        elif event_type == "regenerate":
                            yield f"event: regenerate\ndata: {json.dumps({'message': data.get('message', '')})}\n\n"
                        elif event_type == 'regenerate_failed':
                            yield f"event: regenerate_failed\ndata: {json.dumps({'message': data.get('message', '')})}\n\n"
                    elif mode == "values":
                        final_state = data

                if not (final_state or {}).get('response'):
                    return
                done_data = {"full_response": (final_state or {}).get("response", "")}
                if (final_state or {}).get("brief_updated"):
                    done_data["brief_updated"] = True
                yield f"event: done\ndata: {json.dumps(done_data)}\n\n"
            else:
                # Graph already completed — return final state
                final_state = state.values
                done_data = {"full_response": final_state.get("response", "")}
                if final_state.get("brief_updated"):
                    done_data["brief_updated"] = True
                yield f"event: done\ndata: {json.dumps(done_data)}\n\n"

        except Exception as e:
            log.error(f"Resume streaming error: {e}")
            yield f"event: error\ndata: {json.dumps({'error': str(e)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
