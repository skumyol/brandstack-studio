from dataclasses import dataclass, field
from typing import Any
import uuid

@dataclass
class PresentationRoom:
    room_id: str
    project_id: int
    presenter_token: str
    client_tokens: set[str] = field(default_factory=set)
    current_slide: int = 0
    slide_state: dict[str, Any] = field(default_factory=dict)
    reactions: list[dict[str, Any]] = field(default_factory=list)
    presenter_connections: set[Any] = field(default_factory=set)
    client_connections: dict[str, Any] = field(default_factory=dict)

_rooms: dict[str, PresentationRoom] = {}

def create_room(project_id: int, presenter_user_id: int) -> PresentationRoom:
    room = PresentationRoom(uuid.uuid4().hex, project_id, str(presenter_user_id))
    _rooms[room.room_id] = room
    return room

def join_room(room_id: str, client_token: str) -> PresentationRoom | None:
    room = _rooms.get(room_id)
    if room:
        room.client_tokens.add(client_token)
    return room

def get_room(room_id: str) -> PresentationRoom | None:
    return _rooms.get(room_id)

def close_room(room_id: str) -> None:
    _rooms.pop(room_id, None)

async def disconnect_client_token(token: str) -> None:
    """A revoked review link also loses its existing live connection."""
    for room in list(_rooms.values()):
        connection = room.client_connections.pop(token, None)
        room.client_tokens.discard(token)
        if connection is None:
            continue
        try:
            await connection.send_json({"type": "access_revoked"})
            await connection.close(code=1008)
        except Exception:
            pass
        for presenter in list(room.presenter_connections):
            try:
                await presenter.send_json({"type": "client_count", "client_count": len(room.client_connections)})
            except Exception:
                pass
