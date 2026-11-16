"""Embedding generation with explicit model identity.

The model comes from the admin-configured `embedding` role (default Qwen3
Embedding 8B on OpenRouter). Every stored vector records model + dimension +
index version; search only compares vectors with the *current* identity, and a
model change is handled by the `embeddings.reindex` job, never by mixing vectors.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import math
from dataclasses import dataclass

import httpx
from sqlalchemy.orm import Session

from app.models import User
from app.services.agent_roles import get_role_config
from app.services.model_router import ModelRouter, PROVIDER_URLS

log = logging.getLogger("brandstack")

MOCK_MODEL = "mock-hash"
MOCK_DIM = 64
INDEX_SCHEMA = "v1"  # bump to force a global reindex after chunking changes
MAX_INPUT_CHARS = 8000
BATCH = 32


@dataclass(frozen=True)
class EmbedIdentity:
    provider: str
    model: str
    dim: int  # 0 until the first vector reveals it

    @property
    def index_version(self) -> str:
        return f"{INDEX_SCHEMA}:{self.model}"


def _mock_vector(text: str) -> list[float]:
    """Deterministic bag-of-words hashing vector. Offline stand-in with real lexical signal."""
    vec = [0.0] * MOCK_DIM
    for tok in text.lower().split():
        tok = "".join(c for c in tok if c.isalnum())
        if len(tok) < 3:
            continue
        h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
        vec[h % MOCK_DIM] += 1.0 if (h >> 8) & 1 else -1.0
        vec[(h >> 16) % MOCK_DIM] += 0.5
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def current_identity(db: Session, user: User) -> EmbedIdentity:
    cfg = get_role_config(db, user, "embedding")
    keys = ModelRouter(db, user)._get_all_keys()
    if not cfg.enabled or cfg.provider == "mock" or cfg.provider not in keys:
        return EmbedIdentity("mock", MOCK_MODEL, MOCK_DIM)
    return EmbedIdentity(cfg.provider, cfg.model, 0)


RETRY_STATUS = {429, 500, 502, 503, 504}


async def _post_with_retry(client: httpx.AsyncClient, url: str, headers: dict, body: dict, attempts: int = 3, base_delay: float = 1.0):
    """POST with retry on transient transport errors and 429/5xx (live pilot: one dropped connection crashed a reindex)."""
    last: Exception | None = None
    for n in range(attempts):
        try:
            resp = await client.post(url, headers=headers, json=body)
            if resp.status_code in RETRY_STATUS and n < attempts - 1:
                await asyncio.sleep(base_delay * (3 ** n))
                continue
            resp.raise_for_status()
            return resp
        except httpx.TransportError as e:
            last = e
            log.warning("embedding request failed (%s), attempt %s/%s", type(e).__name__, n + 1, attempts)
            if n < attempts - 1:
                await asyncio.sleep(base_delay * (3 ** n))
    assert last is not None
    raise last


async def embed_texts(db: Session, user: User, texts: list[str]) -> tuple[list[list[float]], EmbedIdentity]:
    """Embed `texts`. Falls back to the mock vector when no embedding key is configured."""
    ident = current_identity(db, user)
    if not texts:
        return [], ident
    if ident.provider == "mock":
        return [_mock_vector(t) for t in texts], ident
    key = ModelRouter(db, user)._get_all_keys()[ident.provider]
    url = PROVIDER_URLS.get(ident.provider, "").replace("/chat/completions", "/embeddings")
    out: list[list[float]] = []
    async with httpx.AsyncClient(timeout=60.0) as client:
        for i in range(0, len(texts), BATCH):
            batch = [t[:MAX_INPUT_CHARS] for t in texts[i:i + BATCH]]
            resp = await _post_with_retry(client, url, {"Authorization": f"Bearer {key}"}, {"model": ident.model, "input": batch})
            rows = sorted(resp.json().get("data", []), key=lambda d: d.get("index", 0))
            if len(rows) != len(batch):
                raise RuntimeError("embedding provider returned a different number of vectors")
            out.extend(r["embedding"] for r in rows)
    dim = len(out[0]) if out else 0
    return out, EmbedIdentity(ident.provider, ident.model, dim)
