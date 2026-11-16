"""Hybrid retrieval over four collections: knowledge, source, conversation, artifact.

Ranking = reciprocal-rank fusion of (a) semantic vector similarity and (b) keyword
(BM25-style) score, then multiplied by authority and recency factors. Vectors are
only compared when their model/dimension match the query's. Everything is scoped
to one project; callers must authorise the project first.

Postgres migration path: replace `_keyword_scores` with tsvector/ts_rank and the
cosine loop with pgvector; the public functions keep their signatures.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import re
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models import Artifact, ArtifactVersion, ChatMessage, KnowledgeRecord, OutputDocument, SearchChunk, User
from app.services.embeddings import embed_texts
from app.services.embedding_service import chunk_text, cosine_similarity

log = logging.getLogger("brandstack")
COLLECTIONS = ("knowledge", "source", "conversation", "artifact")
AUTHORITY_WEIGHT = {"user_confirmed": 1.3, "user_stated": 1.15, "source_supported": 1.05, "inferred": 0.9}
_TOKEN = re.compile(r"[a-z0-9一-鿿]{2,}")


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _tokens(text: str) -> list[str]:
    return _TOKEN.findall((text or "").lower())


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def upsert_chunks(db: Session, user: User, project_id: int, collection: str, ref_type: str, ref_id: int,
                        items: list[dict[str, Any]], authority: str = "inferred") -> int:
    """Replace the chunks of one referenced item. Items: {content, kind?, page?, locator?}.

    Unchanged content (same hash) keeps its existing embedding; only new/changed
    text is embedded.
    """
    existing = db.query(SearchChunk).filter(SearchChunk.project_id == project_id, SearchChunk.collection == collection,
                                            SearchChunk.ref_type == ref_type, SearchChunk.ref_id == ref_id).all()
    by_key = {(c.content_hash, c.page, c.kind): c for c in existing}
    wanted: list[tuple[dict, str]] = []
    keep: set[int] = set()
    new_items: list[tuple[dict, str]] = []
    for it in items:
        content = (it.get("content") or "").strip()
        if not content:
            continue
        h = _hash(content)
        hit = by_key.get((h, it.get("page"), it.get("kind", "text")))
        if hit:
            keep.add(hit.id)
            hit.authority = authority
            hit.locator = json.dumps(it.get("locator") or {})
        else:
            new_items.append((it, h))
        wanted.append((it, h))
    for c in existing:
        if c.id not in keep:
            db.delete(c)
    if new_items:
        vectors, ident = await embed_texts(db, user, [it["content"] for it, _ in new_items])
        for (it, h), vec in zip(new_items, vectors):
            db.add(SearchChunk(
                project_id=project_id, collection=collection, ref_type=ref_type, ref_id=ref_id,
                kind=it.get("kind", "text"), page=it.get("page"), locator=json.dumps(it.get("locator") or {}),
                content=it["content"].strip(), content_hash=h, authority=authority,
                embedding=json.dumps(vec), embed_model=ident.model, embed_dim=len(vec),
                index_version=ident.index_version, created_at=_now(),
            ))
    db.commit()
    return len(new_items)


def delete_chunks(db: Session, project_id: int, ref_type: str, ref_id: int) -> None:
    db.query(SearchChunk).filter(SearchChunk.project_id == project_id, SearchChunk.ref_type == ref_type,
                                 SearchChunk.ref_id == ref_id).delete()
    db.commit()


def _keyword_scores(query: str, docs: list[SearchChunk]) -> dict[int, float]:
    q = _tokens(query)
    if not q or not docs:
        return {}
    toks = {d.id: _tokens(d.content) for d in docs}
    n = len(docs)
    df = Counter(t for ts in toks.values() for t in set(ts))
    avg = sum(len(ts) for ts in toks.values()) / n or 1.0
    k1, b = 1.5, 0.75
    out: dict[int, float] = {}
    for d in docs:
        tf = Counter(toks[d.id])
        dl = len(toks[d.id]) or 1
        score = 0.0
        for term in set(q):
            if term not in tf:
                continue
            idf = math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
            score += idf * (tf[term] * (k1 + 1)) / (tf[term] + k1 * (1 - b + b * dl / avg))
        if score > 0:
            out[d.id] = score
    return out


def _rrf(rank: dict[int, int], k: int = 60) -> dict[int, float]:
    return {i: 1.0 / (k + r) for i, r in rank.items()}


async def hybrid_search(db: Session, user: User, project_id: int, query: str, *,
                        collections: tuple[str, ...] = COLLECTIONS, k: int = 8,
                        ref_type: str | None = None, ref_id: int | None = None,
                        kind: str | None = None, rerank=None) -> list[dict[str, Any]]:
    q = db.query(SearchChunk).filter(SearchChunk.project_id == project_id, SearchChunk.collection.in_(collections))
    if ref_type:
        q = q.filter(SearchChunk.ref_type == ref_type)
    if ref_id is not None:
        q = q.filter(SearchChunk.ref_id == ref_id)
    if kind:
        q = q.filter(SearchChunk.kind == kind)
    docs = q.all()
    if not docs or not (query or "").strip():
        return []

    sem: dict[int, float] = {}
    try:
        (qvec,), ident = await embed_texts(db, user, [query])
    except Exception as e:  # noqa: BLE001 - search must degrade, not fail, when embeddings are unavailable
        log.warning("embedding unavailable (%s); using keyword search only", type(e).__name__)
    else:
        for d in docs:
            # Never compare vectors from different embedding models/dimensions.
            if d.embedding and d.embed_model == ident.model and d.embed_dim == len(qvec):
                sem[d.id] = cosine_similarity(qvec, json.loads(d.embedding))
    sem_rank = {i: r for r, (i, _) in enumerate(sorted(sem.items(), key=lambda x: -x[1]), 1) if sem[i] > 0}
    kw = _keyword_scores(query, docs)
    kw_rank = {i: r for r, (i, _) in enumerate(sorted(kw.items(), key=lambda x: -x[1]), 1)}
    fused: dict[int, float] = {}
    for part in (_rrf(sem_rank), _rrf(kw_rank)):
        for i, v in part.items():
            fused[i] = fused.get(i, 0.0) + v
    now = _now()
    by_id = {d.id: d for d in docs}
    scored = []
    for i, v in fused.items():
        d = by_id[i]
        age_days = max(0.0, (now - d.created_at).total_seconds() / 86400)
        recency = 1.0 + 0.1 * math.exp(-age_days / 30)
        scored.append((v * AUTHORITY_WEIGHT.get(d.authority, 1.0) * recency, d))
    scored.sort(key=lambda x: -x[0])
    top = scored[: max(k * 2, k)] if rerank else scored[:k]
    results = [{"id": d.id, "score": round(s, 6), "collection": d.collection, "ref_type": d.ref_type,
                "ref_id": d.ref_id, "kind": d.kind, "page": d.page, "authority": d.authority,
                "locator": json.loads(d.locator or "{}"), "content": d.content} for s, d in top]
    if rerank:  # optional, only when quality justifies the cost
        results = await rerank(query, results)
    return results[:k]


# ── indexers for the non-source collections ──────────────────────────────────

async def index_knowledge(db: Session, user: User, project_id: int) -> int:
    n = 0
    recs = db.query(KnowledgeRecord).filter(KnowledgeRecord.project_id == project_id,
                                            KnowledgeRecord.status.in_(["accepted", "proposed"])).all()
    for r in recs:
        n += await upsert_chunks(db, user, project_id, "knowledge", "knowledge_record", r.id,
                                 [{"content": f"{r.subject}: {r.content}", "locator": {"category": r.category,
                                                                                         "status": r.status}}],
                                 authority=r.authority)
    live = {r.id for r in recs}
    for c in db.query(SearchChunk).filter(SearchChunk.project_id == project_id, SearchChunk.ref_type == "knowledge_record").all():
        if c.ref_id not in live:
            db.delete(c)
    db.commit()
    return n


async def index_conversation(db: Session, user: User, project_id: int, limit: int = 200) -> int:
    rows = db.query(ChatMessage).filter(ChatMessage.project_id == project_id, ChatMessage.role == "user") \
        .order_by(ChatMessage.id.desc()).limit(limit).all()
    n = 0
    for m in rows:
        if len(m.content.strip()) >= 25:
            n += await upsert_chunks(db, user, project_id, "conversation", "chat_message", m.id,
                                     [{"content": m.content, "locator": {"step": m.workflow_step}}],
                                     authority="user_stated")
    return n


async def index_artifacts(db: Session, user: User, project_id: int) -> int:
    n = 0
    for o in db.query(OutputDocument).filter(OutputDocument.project_id == project_id).all():
        text = f"{o.title}\n{o.content_markdown or ''}"
        parts = chunk_text(text)
        n += await upsert_chunks(db, user, project_id, "artifact", "output", o.id,
                                 [{"content": p, "locator": {"title": o.title, "type": o.output_type}} for p in parts])
    arts = db.query(Artifact).filter(Artifact.project_id == project_id).all()
    live = {a.id for a in arts}
    for a in arts:
        row = db.query(ArtifactVersion).filter(ArtifactVersion.artifact_id == a.id,
                                               ArtifactVersion.version == a.current_version).first()
        if not row:
            continue
        items = [
            {"content": p, "locator": {"title": a.title, "kind": a.kind, "status": a.status,
                                       "version": a.current_version, "stale": a.stale,
                                       "section": s["title"], "section_status": s.get("status", "draft")}}
            for s in json.loads(row.sections_json or "[]")
            for p in chunk_text(f"{s['title']}\n{s['body']}")
        ]
        n += await upsert_chunks(db, user, project_id, "artifact", "artifact", a.id, items,
                                 authority="user_confirmed" if a.status == "approved" else "inferred")
    for c in db.query(SearchChunk).filter(SearchChunk.project_id == project_id,
                                          SearchChunk.ref_type == "artifact").all():
        if c.ref_id not in live:
            db.delete(c)
    db.commit()
    return n


async def reindex_project(db: Session, user: User, project_id: int) -> dict[str, int]:
    return {
        "knowledge": await index_knowledge(db, user, project_id),
        "conversation": await index_conversation(db, user, project_id),
        "artifact": await index_artifacts(db, user, project_id),
        "stale_reembedded": await reembed_stale(db, user, project_id),
    }


async def reembed_stale(db: Session, user: User, project_id: int) -> int:
    """Controlled reindex after an embedding-model change: re-embed chunks whose identity differs."""
    (probe,), ident = await embed_texts(db, user, ["probe"])
    stale = db.query(SearchChunk).filter(SearchChunk.project_id == project_id).all()
    stale = [c for c in stale if c.embed_model != ident.model or c.embed_dim != len(probe)]
    for i in range(0, len(stale), 32):
        batch = stale[i:i + 32]
        vecs, ident2 = await embed_texts(db, user, [c.content for c in batch])
        for c, v in zip(batch, vecs):
            c.embedding, c.embed_model, c.embed_dim = json.dumps(v), ident2.model, len(v)
            c.index_version = ident2.index_version
        db.commit()
    return len(stale)
