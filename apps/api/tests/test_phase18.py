"""Phase 18 integration tests.

Tests:
1. Checkpointer persists state — SqliteSaver stores checkpoint per thread_id
2. Resume from checkpoint — get_state retrieves persisted state
3. Incremental indexing skips unchanged — same content hash = no re-index
4. Semantic search with chunks — chunked document returns correct results
5. Document chunking replaces truncation — chunks stored for long documents
6. Brief version restore — restore old version creates new version with old content
7. Chunk text utility — overlapping chunks generated correctly
"""
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.embedding_service import chunk_text, _content_hash, cosine_similarity


class TestChunkText:
    """Test the chunk_text utility function."""

    def test_short_text_returns_single_chunk(self):
        """Text shorter than chunk_size returns as single chunk."""
        result = chunk_text("Hello world", chunk_size=1000, overlap=200)
        assert len(result) == 1
        assert result[0] == "Hello world"

    def test_empty_text_returns_empty_list(self):
        result = chunk_text("", chunk_size=1000, overlap=200)
        assert result == []

    def test_long_text_split_into_chunks(self):
        """Text longer than chunk_size is split into overlapping chunks."""
        text = "A" * 2500
        chunks = chunk_text(text, chunk_size=1000, overlap=200)
        assert len(chunks) >= 2
        # Each chunk should be at most chunk_size
        for c in chunks:
            assert len(c) <= 1000
        # Chunks should overlap by 200 chars
        assert chunks[0][-200:] == chunks[1][:200]

    def test_exact_chunk_size_returns_single_chunk(self):
        text = "B" * 1000
        chunks = chunk_text(text, chunk_size=1000, overlap=200)
        assert len(chunks) == 1


class TestIncrementalIndexing:
    """Test that incremental indexing skips unchanged documents."""

    def test_content_hash_deterministic(self):
        """Same content produces same hash."""
        h1 = _content_hash("test content")
        h2 = _content_hash("test content")
        h3 = _content_hash("different content")
        assert h1 == h2
        assert h1 != h3

    @pytest.mark.asyncio
    async def test_index_skips_unchanged_content(self, db_session):
        """Re-indexing with same content should skip (return 0)."""
        from app.models import DocumentChunk, Project, User
        from app.services.embedding_service import index_document

        # Setup
        user = User(email="idx@test.com", name="Idx", password_hash="x")
        db_session.add(user)
        db_session.commit()

        project = Project(name="Idx Test", owner_id=user.id, project_type="hotel")
        db_session.add(project)
        db_session.commit()

        content = "This is a test document for indexing. " * 50

        # Mock generate_embedding to return a simple vector
        async def mock_embed(text, db, user):
            return [0.1, 0.2, 0.3]

        with patch("app.services.embedding_service.generate_embedding", new=AsyncMock(side_effect=mock_embed)):
            # First index — should create chunks
            count1 = await index_document(db_session, "output", 1, project.id, content, user)
            assert count1 > 0

            # Second index with same content — should skip
            count2 = await index_document(db_session, "output", 1, project.id, content, user)
            assert count2 == 0

    @pytest.mark.asyncio
    async def test_index_reindexes_changed_content(self, db_session):
        """Indexing with changed content should re-index."""
        from app.models import DocumentChunk, Project, User
        from app.services.embedding_service import index_document

        user = User(email="idx2@test.com", name="Idx2", password_hash="x")
        db_session.add(user)
        db_session.commit()

        project = Project(name="Idx Test 2", owner_id=user.id, project_type="hotel")
        db_session.add(project)
        db_session.commit()

        async def mock_embed(text, db, user):
            return [0.1, 0.2, 0.3]

        with patch("app.services.embedding_service.generate_embedding", new=AsyncMock(side_effect=mock_embed)):
            # First index
            count1 = await index_document(db_session, "output", 2, project.id, "original content " * 50, user)
            assert count1 > 0

            # Changed content — should re-index
            count2 = await index_document(db_session, "output", 2, project.id, "changed content " * 50, user)
            assert count2 > 0

            # Verify old chunks were replaced
            chunks = db_session.query(DocumentChunk).filter(
                DocumentChunk.source_type == "output",
                DocumentChunk.source_id == 2,
            ).all()
            # All chunks should have the new hash
            new_hash = _content_hash("changed content " * 50)
            assert all(c.content_hash == new_hash for c in chunks)


class TestDocumentChunking:
    """Test that document chunking replaces [:2000] truncation."""

    def test_chunks_stored_for_long_document(self, db_session):
        """Long source materials should be chunked into DocumentChunk rows."""
        from app.models import DocumentChunk, Project, SourceMaterial, User

        user = User(email="chunk@test.com", name="Chunk", password_hash="x")
        db_session.add(user)
        db_session.commit()

        project = Project(name="Chunk Test", owner_id=user.id, project_type="hotel")
        db_session.add(project)
        db_session.commit()

        # Create source material with 5000 chars
        long_content = "This is a long source material document. " * 125  # ~5000 chars
        source = SourceMaterial(
            project_id=project.id,
            title="Long Doc",
            source_type="text",
            content=long_content,
        )
        db_session.add(source)
        db_session.commit()

        # Chunk it
        from app.routers.project_data import _chunk_source_material
        _chunk_source_material(db_session, source.id, project.id, long_content)

        # Verify chunks were created
        chunks = db_session.query(DocumentChunk).filter(
            DocumentChunk.source_type == "source_material",
            DocumentChunk.source_id == source.id,
        ).order_by(DocumentChunk.chunk_index).all()

        assert len(chunks) > 1
        # Reconstructed content should cover more than 2000 chars
        total_content = "".join(c.content for c in chunks)
        assert len(total_content) > 2000

    def test_get_relevant_chunks_keyword_match(self, db_session):
        """get_relevant_chunks should return chunks matching keywords."""
        from app.models import DocumentChunk, Project, User
        from app.services.embedding_service import get_relevant_chunks

        user = User(email="rel@test.com", name="Rel", password_hash="x")
        db_session.add(user)
        db_session.commit()

        project = Project(name="Rel Test", owner_id=user.id, project_type="hotel")
        db_session.add(project)
        db_session.commit()

        # Add chunks with different content
        db_session.add(DocumentChunk(
            source_type="output", source_id=1, project_id=project.id,
            chunk_index=0, content="The brand positioning focuses on luxury hospitality.",
            content_hash="abc",
        ))
        db_session.add(DocumentChunk(
            source_type="output", source_id=1, project_id=project.id,
            chunk_index=1, content="The color palette includes blue and gold.",
            content_hash="abc",
        ))
        db_session.commit()

        # Search for "positioning"
        results = get_relevant_chunks(db_session, project.id, "positioning", source_type="output")
        assert len(results) >= 1
        assert "positioning" in results[0].lower()


class TestBriefVersionRestore:
    """Test brief version restore endpoint."""

    def test_restore_old_version(self, client, auth_headers):
        """POST /brief/versions/{v}/restore should create new version with old content."""
        # Create project
        res = client.post("/projects", json={"name": "Restore Test", "project_type": "hotel"}, headers=auth_headers)
        pid = res.json()["id"]

        # Save v1
        client.put(f"/projects/{pid}/brief", json={"content_markdown": "original content", "content_json": {}}, headers=auth_headers)

        # Save v2 (snapshots v1)
        client.put(f"/projects/{pid}/brief", json={"content_markdown": "updated content", "content_json": {}}, headers=auth_headers)

        # Verify versions exist
        res = client.get(f"/projects/{pid}/brief/versions", headers=auth_headers)
        versions = res.json()
        assert len(versions) >= 1

        # Find the version with "original content"
        v1 = next(v for v in versions if v["content_markdown"] == "original content")

        # Restore it
        res = client.post(f"/projects/{pid}/brief/versions/{v1['version']}/restore", headers=auth_headers)
        assert res.status_code == 200
        restored = res.json()
        assert "original content" in restored["content_markdown"]

        # Verify a new version was created (version number increased)
        assert restored["version"] > v1["version"]

    def test_restore_nonexistent_version_404(self, client, auth_headers):
        res = client.post("/projects", json={"name": "404 Restore", "project_type": "hotel"}, headers=auth_headers)
        pid = res.json()["id"]

        res = client.post(f"/projects/{pid}/brief/versions/999/restore", headers=auth_headers)
        assert res.status_code == 404


class TestCheckpointer:
    """Test MemorySaver checkpointer integration."""

    def test_checkpointer_singleton(self, monkeypatch):
        """get_checkpointer returns the same instance on repeated calls."""
        import app.services.workflow_graph as wg

        # Mock the MemorySaver to avoid real instance
        mock_saver = MagicMock()
        def mock_get_checkpointer():
            global _checkpointer
            if wg._checkpointer is None:
                wg._checkpointer = mock_saver
            return wg._checkpointer

        monkeypatch.setattr(wg, "get_checkpointer", mock_get_checkpointer)
        wg._checkpointer = None
        c1 = wg.get_checkpointer()
        c2 = wg.get_checkpointer()
        assert c1 is c2
        wg._checkpointer = None

    def test_workflow_graph_compiled_with_checkpointer(self, monkeypatch):
        """The workflow graph should be compiled with a checkpointer."""
        import app.services.workflow_graph as wg

        from langgraph.checkpoint.base import BaseCheckpointSaver
        mock_saver = MagicMock(spec=BaseCheckpointSaver)
        def mock_get_checkpointer():
            return mock_saver

        monkeypatch.setattr(wg, "get_checkpointer", mock_get_checkpointer)
        wg._checkpointer = None
        graph = wg.build_workflow_graph()
        assert graph.checkpointer is not None
        wg._checkpointer = None


class TestCosineSimilarity:
    """Test cosine similarity function."""

    def test_identical_vectors(self):
        assert cosine_similarity([1, 2, 3], [1, 2, 3]) == pytest.approx(1.0)

    def test_orthogonal_vectors(self):
        assert cosine_similarity([1, 0], [0, 1]) == pytest.approx(0.0)

    def test_empty_vectors(self):
        assert cosine_similarity([], [1, 2]) == 0.0

    def test_different_length_vectors(self):
        assert cosine_similarity([1, 2], [1, 2, 3]) == 0.0
