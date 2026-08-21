"""In-memory pub/sub event bus for real-time output collaboration.

Simple async pub/sub for broadcasting output changes to connected SSE clients.
No external dependencies — uses asyncio.Queue per subscriber.
"""
from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from typing import Any

log = logging.getLogger("brandstack")

# Per-project subscriber queues
_subscribers: dict[int, list[asyncio.Queue]] = defaultdict(list)


def subscribe(project_id: int) -> asyncio.Queue:
    """Subscribe to output change events for a project. Returns a queue to await."""
    q: asyncio.Queue = asyncio.Queue(maxsize=32)
    _subscribers[project_id].append(q)
    log.debug(f"Event bus: subscriber added for project {project_id} (total: {len(_subscribers[project_id])})")
    return q


def unsubscribe(project_id: int, q: asyncio.Queue) -> None:
    """Remove a subscriber from a project's event bus."""
    if q in _subscribers[project_id]:
        _subscribers[project_id].remove(q)
        log.debug(f"Event bus: subscriber removed for project {project_id} (total: {len(_subscribers[project_id])})")


async def publish(project_id: int, event: dict[str, Any]) -> None:
    """Broadcast an event to all subscribers of a project. Non-blocking."""
    subs = _subscribers.get(project_id, [])
    for q in subs:
        try:
            q.put_nowait(event)
        except asyncio.QueueFull:
            log.warning(f"Event bus: queue full for project {project_id}, dropping event")
    log.debug(f"Event bus: published to {len(subs)} subscribers for project {project_id}: {event.get('type')}")


def subscriber_count(project_id: int) -> int:
    """Return the number of active subscribers for a project."""
    return len(_subscribers.get(project_id, []))
