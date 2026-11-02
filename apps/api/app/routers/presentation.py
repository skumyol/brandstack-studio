import json
import time
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.core.security import decode_access_token
from app.db.session import get_db
from app.deps import get_current_user
from app.models import ChatMessage, ClientAccess, OutputDocument, Project, User
from app.routers.projects import ensure_owner, ensure_editor
from app.routers.client_access import _get_access
from app.services.event_bus import publish
from app.services.model_router import ModelRouter
from app.services.presentation_rooms import create_room, get_room, join_room, close_room

router = APIRouter(tags=["presentation"])
_last_questions: dict[str, float] = {}

class RevisionRequest(BaseModel):
    output_id: int
    instruction: str
    slide_index: int = 0

async def broadcast(room, message, *, clients=True, presenter=True):
    targets = list(room.presenter_connections) if presenter else []
    if clients:
        targets += list(room.client_connections.values())
    for connection in targets:
        try: await connection.send_json(message)
        except Exception: pass

def _client_access(room_id: str, token: str, db: Session):
    room = get_room(room_id)
    access = _get_access(token, db)
    if not room or not access or access.project_id != room.project_id:
        raise HTTPException(status_code=404, detail="Presentation room or access link not found")
    return room, access

@router.post("/projects/{project_id}/presentation/start")
def start_presentation(project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ensure_editor(project_id, db, user)
    room = create_room(project_id, user.id)
    return {"room_id": room.room_id, "join_url": f"/client/live/{room.room_id}"}

@router.post("/presentation/{room_id}/end")
async def end_presentation(room_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    room = get_room(room_id)
    if not room: raise HTTPException(status_code=404, detail="Presentation room not found")
    ensure_editor(room.project_id, db, user)
    await broadcast(room, {"type": "room_ended"})
    close_room(room_id)
    for connection in list(room.presenter_connections) + list(room.client_connections.values()):
        try: await connection.close(code=1000)
        except Exception: pass
    return {"ok": True}

@router.get("/presentation/{room_id}/status")
def presentation_status(room_id: str):
    room = get_room(room_id)
    if not room: raise HTTPException(status_code=404, detail="Presentation room not found")
    return {"active": True, "room_id": room.room_id, "project_id": room.project_id, "current_slide": room.current_slide, "client_count": len(room.client_connections), "reactions": room.reactions[-20:]}

@router.websocket("/presentation/{room_id}/presenter")
async def presenter_socket(websocket: WebSocket, room_id: str, db: Session = Depends(get_db)):
    room = get_room(room_id)
    raw = websocket.cookies.get("brandstack_token")
    subject = decode_access_token(raw) if raw else None
    user = db.query(User).filter(User.id == int(subject)).first() if subject and subject.isdigit() else None
    if not room or not user or room.presenter_token != str(user.id):
        await websocket.close(code=1008); return
    try:
        ensure_editor(room.project_id, db, user)
    except HTTPException:
        await websocket.close(code=1008); return
    presenter_user_id = user.id
    await websocket.accept(); room.presenter_connections.add(websocket)
    await websocket.send_json({"type": "presenter_status", "current_slide": room.current_slide, "client_count": len(room.client_connections)})
    try:
        while True:
            message = await websocket.receive_json(); kind = message.get("type")
            db.expire_all()
            user = db.query(User).filter(User.id == presenter_user_id).first()
            if not user:
                await websocket.close(code=1008); return
            try:
                ensure_editor(room.project_id, db, user)
            except HTTPException:
                await websocket.close(code=1008); return
            if kind == "slide_change":
                room.current_slide = max(0, int(message.get("slide_index", 0)))
                await broadcast(room, {"type": "slide_change", "slide_index": room.current_slide}, presenter=False)
            elif kind == "slide_state":
                room.slide_state = message.get("state", {})
                await broadcast(room, {"type": "slide_state", "state": room.slide_state}, presenter=False)
            elif kind == "revision_approved":
                output = db.query(OutputDocument).filter(OutputDocument.id == message.get("output_id"), OutputDocument.project_id == room.project_id).first()
                if output and isinstance(message.get("content"), str) and message["content"]:
                    from app.models import OutputVersion
                    db.add(OutputVersion(output_document_id=output.id, version=output.version, content_markdown=output.content_markdown))
                    if output.content_markdown != message["content"]:
                        # Applying a revision in the live room explicitly shares
                        # it for review, but cannot carry an older approval.
                        output.status = "reviewed"
                    output.version += 1
                    output.content_markdown = message["content"]
                    db.commit()
                    await publish(room.project_id, {"type": "output_updated", "output_id": output.id, "title": output.title, "version": output.version, "user": user.name})
                    await broadcast(room, {"type": "revision_applied", "output_id": output.id, "content": output.content_markdown})
    except WebSocketDisconnect:
        pass
    finally:
        room.presenter_connections.discard(websocket)

@router.websocket("/presentation/{room_id}/client/{token}")
async def client_socket(websocket: WebSocket, room_id: str, token: str, db: Session = Depends(get_db)):
    room = get_room(room_id)
    try: access = _get_access(token, db)
    except HTTPException:
        await websocket.close(code=1008); return
    if not room or not access or access.project_id != room.project_id:
        await websocket.close(code=1008); return
    await websocket.accept(); join_room(room_id, token); room.client_connections[token] = websocket
    await broadcast(room, {"type": "client_count", "client_count": len(room.client_connections)}, clients=False)
    await websocket.send_json({"type": "presenter_status", "current_slide": room.current_slide})
    try:
        while True:
            message = await websocket.receive_json(); kind = message.get("type")
            db.expire_all()
            try: _get_access(token, db)
            except HTTPException:
                await websocket.send_json({"type": "access_revoked"})
                await websocket.close(code=1008)
                break
            if not get_room(room_id):
                await websocket.send_json({"type": "room_ended"})
                await websocket.close(code=1000)
                break
            if kind == "reaction":
                reaction = {"token": token, "reaction": message.get("reaction", "question"), "ts": time.time()}; room.reactions.append(reaction)
                await broadcast(room, {"type": "reaction", **reaction}, clients=False)
            elif kind == "raise_hand":
                await broadcast(room, {"type": "raise_hand", "token": token}, clients=False)
            elif kind == "question":
                now = time.time()
                if now - _last_questions.get(token, 0) < 10: await websocket.send_json({"type": "qa_error", "message": "Please wait a few seconds before asking another question."}); continue
                _last_questions[token] = now
                question = str(message.get("question", ""))[:1000]
                project = db.query(Project).filter(Project.id == room.project_id).first(); owner = db.query(User).filter(User.id == project.owner_id).first()
                shared_outputs = db.query(OutputDocument).filter(OutputDocument.project_id == room.project_id, OutputDocument.status.in_(["reviewed", "approved", "used_in_deck"])).order_by(OutputDocument.id.asc()).all()
                context = "\n\n".join(f"{output.title}\n{output.content_markdown}" for output in shared_outputs) or project.name
                router = ModelRouter(db, owner)
                from app.services.model_routing import resolve_model
                provider, model = resolve_model("auto", "auto", "presentation", list(router._get_all_keys().keys()))
                try:
                    answer = await router.complete(provider, model, [{"role":"system","content":"Answer the client's question based on project context. Be concise, professional, and avoid jargon."},{"role":"user","content":f"Context:\n{context[:8000]}\n\nQuestion: {question}"}])
                except Exception:
                    await websocket.send_json({"type":"qa_error", "message":"The answer could not be generated. Your question is kept; try again shortly."})
                    continue
                db.add(ChatMessage(project_id=room.project_id, user_id=owner.id, role="assistant", content=f"Q: {question}\nA: {answer}", provider="auto", model="auto", agent="client_qa", workflow_step="presentation", thread_id=0)); db.commit()
                await broadcast(room, {"type":"qa_answer", "question": question, "answer": answer})
            elif kind == "revision_request":
                await broadcast(room, {"type":"revision_request", "token": token, "output_id": message.get("output_id"), "instruction": message.get("instruction", "")}, clients=False)
    except WebSocketDisconnect:
        pass
    finally:
        if room.client_connections.get(token) is websocket:
            room.client_connections.pop(token, None); room.client_tokens.discard(token)
        await broadcast(room, {"type": "client_count", "client_count": len(room.client_connections)}, clients=False)

@router.post("/presentation/{room_id}/revise")
async def revise_presentation(room_id: str, payload: RevisionRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    room = get_room(room_id)
    if not room: raise HTTPException(status_code=404, detail="Presentation room not found")
    ensure_editor(room.project_id, db, user)
    output = db.query(OutputDocument).filter(OutputDocument.id == payload.output_id, OutputDocument.project_id == room.project_id).first()
    if not output: raise HTTPException(status_code=404, detail="Output not found")
    router = ModelRouter(db, user)
    from app.services.model_routing import resolve_model
    provider, model = resolve_model("auto", "auto", "presentation", list(router._get_all_keys().keys()))
    revision = await router.complete(provider, model, [{"role":"system","content":"Revise the supplied client presentation content. Return only the revised content."},{"role":"user","content":f"Original:\n{output.content_markdown}\n\nInstruction: {payload.instruction}"}])
    await broadcast(room, {"type":"revision_ready", "output_id": output.id, "slide_index": payload.slide_index, "content": revision})
    return {"ok": True, "output_id": output.id, "content": revision}

@router.post("/presentation/{room_id}/ask")
def ask_presentation(room_id: str):
    room = get_room(room_id)
    if not room: raise HTTPException(status_code=404, detail="Presentation room not found")
    return {"ok": True, "message": "Use the live WebSocket connection to ask a question."}
