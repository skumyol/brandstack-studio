"""Embedding service for semantic search across project outputs.

Generates and stores chunked embeddings for output documents and source materials,
and provides semantic search using cosine similarity. Falls back to ILIKE keyword
matching when no embedding provider is available.

Phase 18: Replaced full-document embeddings with chunk-based indexing.
"""
from __future__ import annotations

import hashlib
import json
import logging
from sqlalchemy.orm import Session
from app.models import DocumentChunk, OutputDocument, OutputEmbedding, Project, SourceMaterial, User
from app.services.model_router import ModelRouter

log = logging.getLogger("brandstack")

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(y * y for y in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Split text into overlapping chunks.

    Returns a list of text chunks, each approximately `chunk_size` chars,
    with `overlap` chars of overlap between consecutive chunks.
    """
    if not text or len(text) <= chunk_size:
        return [text] if text else []
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        if end >= len(text):
            break
        start = end - overlap
    return chunks


def _content_hash(text: str) -> str:
    """Compute SHA256 hash of text content."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def generate_embedding(text: str, db: Session, user: User) -> list[float]:
    """Generate an embedding vector for the given text.

    Returns empty list if no embedding provider is available.
    """
    router = ModelRouter(db, user)
    return await router.embed(text)


async def index_document(
    db: Session,
    source_type: str,
    source_id: int,
    project_id: int,
    content: str,
    user: User,
) -> int:
    """Chunk and index a document for semantic search.

    Skips re-indexing if content hasn't changed (hash-based).
    Returns the number of chunks indexed (0 if skipped).
    """
    new_hash = _content_hash(content)

    # Check if existing chunks have the same hash
    existing = db.query(DocumentChunk).filter(
        DocumentChunk.source_type == source_type,
        DocumentChunk.source_id == source_id,
    ).all()

    if existing and all(c.content_hash == new_hash for c in existing):
        return 0  # Content unchanged, skip

    # Delete old chunks
    for old in existing:
        db.delete(old)
    db.flush()

    # Chunk the text
    chunks = chunk_text(content)
    if not chunks:
        return 0

    # Generate embeddings for each chunk
    indexed = 0
    for i, chunk_content in enumerate(chunks):
        embedding = await generate_embedding(chunk_content, db, user)
        db.add(DocumentChunk(
            source_type=source_type,
            source_id=source_id,
            project_id=project_id,
            chunk_index=i,
            content=chunk_content,
            content_hash=new_hash,
            embedding=json.dumps(embedding) if embedding else "",
        ))
        indexed += 1

    db.commit()
    log.info(f"Indexed {indexed} chunks for {source_type}:{source_id}")
    return indexed


def get_relevant_chunks(
    db: Session,
    project_id: int,
    query: str,
    source_type: str | None = None,
    source_id: int | None = None,
    max_chunks: int = 5,
    max_chars: int = 2000,
) -> list[str]:
    """Retrieve relevant document chunks for a project using keyword matching.

    Used as a fast fallback when embeddings are not available.
    Returns list of chunk content strings, up to max_chars total.
    """
    q = db.query(DocumentChunk).filter(
        DocumentChunk.project_id == project_id,
    )
    if source_type:
        q = q.filter(DocumentChunk.source_type == source_type)
    if source_id is not None:
        q = q.filter(DocumentChunk.source_id == source_id)

    chunks = q.all()
    if not chunks:
        return []

    keywords = [k.strip().lower() for k in query.split() if len(k.strip()) >= 3]
    scored = []
    for chunk in chunks:
        text_lower = chunk.content.lower()
        score = sum(1 for kw in keywords if kw in text_lower) if keywords else 1
        if score > 0:
            scored.append((score, chunk.chunk_index, chunk.content))

    scored.sort(key=lambda x: (-x[0], x[1]))

    result = []
    total = 0
    for _, _, content in scored[:max_chunks]:
        if total + len(content) > max_chars:
            remaining = max_chars - total
            if remaining > 100:
                result.append(content[:remaining] + "...")
            break
        result.append(content)
        total += len(content)

    return result


async def semantic_search(
    db: Session,
    user: User,
    query: str,
    limit: int = 10,
) -> list[dict]:
    """Search across user's outputs using chunked embedding cosine similarity.

    Returns list of {project_name, project_id, output_type, title, excerpt, score}.
    Falls back to empty list if no embeddings exist or no provider available.
    """
    # Get all user's project IDs
    from app.deps import visible_projects
    projects = visible_projects(db, user).all()
    project_ids = [p.id for p in projects]
    project_map = {p.id: p for p in projects}

    # Get all chunks with embeddings for user's projects
    chunks_q = db.query(DocumentChunk).filter(
        DocumentChunk.project_id.in_(project_ids),
        DocumentChunk.embedding != "",
    ).all()

    if not chunks_q:
        return []

    # Generate query embedding
    query_embedding = await generate_embedding(query, db, user)
    if not query_embedding:
        return []

    # Score each chunk, aggregate by source document
    doc_scores: dict[tuple[str, int], float] = {}
    doc_chunks: dict[tuple[str, int], str] = {}

    for chunk in chunks_q:
        emb = json.loads(chunk.embedding) if chunk.embedding else []
        if not emb:
            continue

        score = cosine_similarity(query_embedding, emb)
        if score < 0.01:
            continue

        key = (chunk.source_type, chunk.source_id)
        if score > doc_scores.get(key, 0):
            doc_scores[key] = score
            doc_chunks[key] = chunk.content[:200] + "..."

    # Build results from output documents
    results: list[dict] = []
    for (source_type, source_id), score in doc_scores.items():
        if source_type == "output":
            output = db.query(OutputDocument).filter(OutputDocument.id == source_id).first()
            if not output:
                continue
            project = project_map.get(output.project_id)
            if not project:
                continue
            results.append({
                "project_name": project.name,
                "project_id": project.id,
                "output_type": output.output_type,
                "title": output.title,
                "excerpt": doc_chunks[(source_type, source_id)],
                "score": score,
            })
        elif source_type == "source_material":
            source = db.query(SourceMaterial).filter(SourceMaterial.id == source_id).first()
            if not source:
                continue
            project = project_map.get(source.project_id)
            if not project:
                continue
            results.append({
                "project_name": project.name,
                "project_id": project.id,
                "output_type": "source_material",
                "title": source.title,
                "excerpt": doc_chunks[(source_type, source_id)],
                "score": score,
            })

    results.sort(key=lambda r: r["score"], reverse=True)
    return results[:limit]


# ── Legacy compatibility ─────────────────────────────────────────────────────

def store_embedding(db: Session, output_id: int, embedding: list[float], model: str = "text-embedding-3-small") -> None:
    """Store or update the embedding for an output document (legacy, pre-chunking)."""
    existing = db.query(OutputEmbedding).filter(
        OutputEmbedding.output_document_id == output_id
    ).first()

    embedding_json = json.dumps(embedding)

    if existing:
        existing.embedding = embedding_json
        existing.model = model
    else:
        db.add(OutputEmbedding(
            output_document_id=output_id,
            embedding=embedding_json,
            model=model,
        ))
    db.commit()
