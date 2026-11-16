"""Cap each LLM attempt and retry once.

Provider latency is erratic (live pilots: the same call took 48s once and over 240s the next time), so one hung
attempt should not sink a whole background task. Each attempt gets its own deadline; only timeouts and
provider-unavailable errors are retried.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Awaitable, Callable, TypeVar

from app.services.model_router import ProviderUnavailableError

log = logging.getLogger("brandstack")
T = TypeVar("T")


async def with_retry(make_call: Callable[[], Awaitable[T]], *, attempt_sec: float, attempts: int = 2, label: str = "llm") -> T:
    last: BaseException | None = None
    for n in range(attempts):
        try:
            return await asyncio.wait_for(make_call(), timeout=attempt_sec)
        except (asyncio.TimeoutError, ProviderUnavailableError) as e:
            last = e
            log.warning("%s attempt %s/%s failed: %s", label, n + 1, attempts, type(e).__name__)
    assert last is not None
    raise last
