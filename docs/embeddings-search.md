# Embeddings & Semantic Search

## Overview

BrandStack uses embedding-based semantic search as the primary search mechanism, with ILIKE keyword matching as a fallback when no embedding provider key is available.

## Embedding Service (`app/services/embedding_service.py`)

### Chunking

Text is split into overlapping chunks before embedding:
- **Chunk size**: 1000 characters
- **Overlap**: 200 characters
- Chunks stored in `DocumentChunk` model with `content_hash` for incremental indexing

### Embedding Generation

- Uses OpenAI-compatible embeddings API (`text-embedding-3-small` by default)
- Falls back to OpenRouter if OpenAI key is not available
- Input capped at 8000 characters
- Embeddings stored as JSON arrays in `DocumentChunk.embedding` and `OutputEmbedding` tables

### Incremental Indexing

- Each chunk has a `content_hash` (SHA-256)
- Re-indexing skips chunks whose content hasn't changed
- Triggers on output create/update and source material ingestion

## Semantic Search

### Cross-Project Search (`search_cross_project`)

1. Generate embedding for the query
2. Retrieve all chunks for the user's projects
3. Compute cosine similarity between query embedding and chunk embeddings
4. Return top results ranked by similarity score

### Cosine Similarity

```python
cosine_similarity(a, b) = dot(a, b) / (||a|| * ||b||)
```

Computed in Python (no external vector DB). Returns 0.0 for empty or mismatched-length vectors.

### Fallback to ILIKE

When no embedding provider key is available:
- `search_cross_project()` falls back to ILIKE keyword matching
- Scores by count of matched keywords
- Results are still functional but less semantically relevant

## Data Models

- **`OutputEmbedding`** — Full-document embeddings (legacy, still used for backward compatibility)
- **`DocumentChunk`** — Chunked text with per-chunk embeddings (current approach)
  - `source_type`: "output" or "source_material"
  - `source_id`: FK to the source record
  - `project_id`: FK to the project
  - `chunk_index`: Position in the document
  - `content`: The chunk text
  - `content_hash`: SHA-256 for incremental indexing
  - `embedding`: JSON array of floats

## Context Retrieval Integration

The context retrieval service (`context_retrieval.py`) uses semantic search for:
- Cross-project search (finding relevant outputs from other projects)
- Smart chat history selection (scoring message relevance to the current query)

## Limitations

- No vector DB index — cosine similarity computed in Python over all chunks. Fine for hundreds of projects; would need pgvector or similar for scale.
- Embeddings require an API key — falls back to ILIKE when unavailable.
- Chunk size is fixed (1000 chars) — not adaptive to document structure.
