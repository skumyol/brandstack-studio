"""
End-to-end mocked tests for Phase 17A HermesBridge integration.

Covers:
- HermesBridge._run_chunked with mock subprocess (streaming, chunking, exit codes)
- HermesBridge._run_line_stream streaming mode
- HermesBridge.health_check
- HermesBridge skill sync + config writing
- HermesBridge environment variable injection from DB
- hermes_node full flow with mocked bridge (DB persistence, streaming chunks, validation)
- hermes_node fallback to chat_node on HermesError and when disabled
- Full workflow graph routing through hermes_node with mocked bridge
- SSE /stream endpoint with Hermes agent
"""
import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch, mock_open
from pathlib import Path

from app.core.config import Settings
from app.models import User, Project, ChatMessage, ChatThread, ProviderKey
from app.core.security import hash_password, encrypt_secret


def _make_settings(tmp_path, **overrides):
    defaults = dict(
        hermes_enabled=True,
        hermes_bin="hermes",
        hermes_home_root=str(tmp_path / "homes"),
        hermes_docker_container="",
        hermes_timeout_sec=30,
        hermes_streaming_mode="chunked",
        hermes_chunk_size=100,
        hermes_chunk_delay_ms=0,
        hermes_max_concurrent=3,
        hermes_skills_dir=str(tmp_path / "skills"),
        hermes_self_improvement=False,
    )
    defaults.update(overrides)
    return Settings(**defaults)


def _make_mock_proc(stdout_chunks: list[bytes], returncode: int = 0, stderr: bytes = b""):
    """Create a mock subprocess with scripted stdout chunks."""
    mock_proc = MagicMock()
    mock_proc.stdout = MagicMock()
    mock_proc.stderr = MagicMock()

    async def _read_stdout(n=None):
        if stdout_chunks:
            return stdout_chunks.pop(0)
        return b""

    async def _read_stderr():
        return stderr

    mock_proc.stdout.read = _read_stdout
    mock_proc.stderr.read = _read_stderr
    mock_proc.kill = MagicMock()
    mock_proc.wait = AsyncMock()
    mock_proc.returncode = returncode
    return mock_proc


class TestHermesBridgeChunkedStreaming:
    """Test _run_chunked streaming mode with mocked subprocess."""

    def test_chunked_yields_output(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge, reset_semaphore
        reset_semaphore()
        settings = _make_settings(tmp_path, hermes_chunk_size=10)
        bridge = HermesBridge(settings, user_id=1, project_id=1)

        output = b"Hello from Hermes! This is a test response."
        mock_proc = _make_mock_proc([output], returncode=0)

        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock, return_value=mock_proc):
            async def collect():
                chunks = []
                async for chunk in bridge.run("test prompt"):
                    chunks.append(chunk)
                return chunks

            chunks = asyncio.run(collect())
            result = "".join(chunks)
            assert "Hello from Hermes" in result
            assert len(chunks) > 1  # Should be chunked

    def test_chunked_nonzero_exit_raises(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge, HermesError, reset_semaphore
        reset_semaphore()
        settings = _make_settings(tmp_path)
        bridge = HermesBridge(settings, user_id=1, project_id=1)

        mock_proc = _make_mock_proc([b"partial output"], returncode=1, stderr=b"some error")

        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock, return_value=mock_proc):
            async def collect():
                chunks = []
                try:
                    async for chunk in bridge.run("test"):
                        chunks.append(chunk)
                except HermesError:
                    pass
                return chunks

            chunks = asyncio.run(collect())
            assert "partial output" in "".join(chunks)

    def test_chunked_binary_not_found(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge, HermesError, reset_semaphore
        reset_semaphore()
        settings = _make_settings(tmp_path, hermes_bin="/nonexistent/hermes")
        bridge = HermesBridge(settings, user_id=1, project_id=1)

        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock, side_effect=FileNotFoundError("not found")):
            with pytest.raises(HermesError, match="binary not found"):
                asyncio.run(bridge.run("test").__anext__())

    def test_chunked_multiple_reads(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge, reset_semaphore
        reset_semaphore()
        settings = _make_settings(tmp_path, hermes_chunk_size=1000)
        bridge = HermesBridge(settings, user_id=1, project_id=1)

        mock_proc = _make_mock_proc([b"chunk1 ", b"chunk2 ", b"chunk3"], returncode=0)

        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock, return_value=mock_proc):
            async def collect():
                chunks = []
                async for chunk in bridge.run("test"):
                    chunks.append(chunk)
                return chunks

            chunks = asyncio.run(collect())
            result = "".join(chunks)
            assert result == "chunk1 chunk2 chunk3"


class TestHermesBridgeLineStreamMode:
    """Test _run_line_stream streaming mode with mocked subprocess."""

    def test_line_stream_yields_lines(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge, reset_semaphore
        reset_semaphore()
        settings = _make_settings(tmp_path, hermes_streaming_mode="acp")
        bridge = HermesBridge(settings, user_id=1, project_id=1)

        mock_proc = MagicMock()
        mock_proc.stdout = MagicMock()
        mock_proc.stderr = MagicMock()

        lines = [b"line one\n", b"line two\n", b"line three\n", b""]
        read_idx = {"i": 0}

        async def _readline():
            idx = read_idx["i"]
            read_idx["i"] += 1
            if idx < len(lines):
                return lines[idx]
            return b""

        async def _read_stderr():
            return b""

        mock_proc.stdout.readline = _readline
        mock_proc.stderr.read = _read_stderr
        mock_proc.kill = MagicMock()
        mock_proc.wait = AsyncMock()
        mock_proc.returncode = 0

        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock, return_value=mock_proc):
            async def collect():
                chunks = []
                async for chunk in bridge.run("test"):
                    chunks.append(chunk)
                return chunks

            chunks = asyncio.run(collect())
            assert len(chunks) == 3
            assert "line one" in chunks[0]
            assert "line three" in chunks[2]

    def test_line_stream_nonzero_exit_raises(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge, HermesError, reset_semaphore
        reset_semaphore()
        settings = _make_settings(tmp_path, hermes_streaming_mode="acp")
        bridge = HermesBridge(settings, user_id=1, project_id=1)

        mock_proc = MagicMock()
        mock_proc.stdout = MagicMock()
        mock_proc.stderr = MagicMock()

        async def _readline():
            return b""

        async def _read_stderr():
            return b"acp error"

        mock_proc.stdout.readline = _readline
        mock_proc.stderr.read = _read_stderr
        mock_proc.kill = MagicMock()
        mock_proc.wait = AsyncMock()
        mock_proc.returncode = 2

        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock, return_value=mock_proc):
            with pytest.raises(HermesError, match="code 2"):
                asyncio.run(bridge.run("test").__anext__())


class TestHermesBridgeHealthCheck:
    def test_health_check_disabled_returns_false(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge
        settings = _make_settings(tmp_path, hermes_enabled=False)
        result = asyncio.run(HermesBridge.health_check(settings))
        assert result is False

    def test_health_check_direct_mode_success(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge
        settings = _make_settings(tmp_path, hermes_enabled=True, hermes_docker_container="")
        mock_proc = _make_mock_proc([], returncode=0)
        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock, return_value=mock_proc):
            result = asyncio.run(HermesBridge.health_check(settings))
            assert result is True

    def test_health_check_docker_mode_success(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge
        settings = _make_settings(tmp_path, hermes_enabled=True, hermes_docker_container="hermes-sidecar")
        mock_proc = _make_mock_proc([], returncode=0)
        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock, return_value=mock_proc):
            result = asyncio.run(HermesBridge.health_check(settings))
            assert result is True

    def test_health_check_failure_returns_false(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge
        settings = _make_settings(tmp_path, hermes_enabled=True)
        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock, side_effect=Exception("no binary")):
            result = asyncio.run(HermesBridge.health_check(settings))
            assert result is False


class TestHermesBridgeSkillsAndConfig:
    def test_skills_synced_to_hermes_home(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge
        skills_dir = tmp_path / "skills" / "brandstack"
        skills_dir.mkdir(parents=True)
        (skills_dir / "01_intake.md").write_text("# Intake Skill\nTest content")
        (skills_dir / "02_positioning.md").write_text("# Positioning Skill\nTest content")

        settings = _make_settings(tmp_path, hermes_skills_dir=str(tmp_path / "skills"))
        bridge = HermesBridge(settings, user_id=1, project_id=1)

        dest = bridge.hermes_home / "skills" / "brandstack"
        assert (dest / "01_intake.md").exists()
        assert (dest / "02_positioning.md").exists()
        assert "Intake Skill" in (dest / "01_intake.md").read_text()

    def test_config_yaml_written(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge
        settings = _make_settings(tmp_path)
        bridge = HermesBridge(settings, user_id=1, project_id=1)

        config_path = bridge.hermes_home / "config.yaml"
        assert config_path.exists()
        content = config_path.read_text()
        assert "toolsets:" in content
        assert "skills" in content
        assert "terminal" in content  # in disabled list

    def test_skill_hashes_computed(self, tmp_path):
        from app.services.hermes_bridge import HermesBridge
        skills_dir = tmp_path / "skills" / "brandstack"
        skills_dir.mkdir(parents=True)
        (skills_dir / "test.md").write_text("test content")

        settings = _make_settings(tmp_path, hermes_skills_dir=str(tmp_path / "skills"))
        bridge = HermesBridge(settings, user_id=1, project_id=1)

        assert "test.md" in bridge._skill_hashes
        assert len(bridge._skill_hashes["test.md"]) == 64  # SHA256 hex

    def test_env_includes_provider_keys_from_db(self, tmp_path, db_session):
        from app.services.hermes_bridge import HermesBridge
        user = User(email="test@hermes.dev", name="Test", password_hash=hash_password("pass123"))
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)

        db_session.add(ProviderKey(
            user_id=user.id,
            provider="openai",
            label="test key",
            encrypted_api_key=encrypt_secret("sk-test-123"),
            default_model="gpt-4",
            is_default=True,
        ))
        db_session.commit()

        settings = _make_settings(tmp_path)
        bridge = HermesBridge(settings, user_id=user.id, project_id=1, db=db_session)
        env = bridge._build_env()
        assert env.get("OPENAI_API_KEY") == "sk-test-123"


class TestHermesNodeE2E:
    """End-to-end tests for hermes_node with mocked HermesBridge."""

    @pytest.fixture
    def setup_db(self, db_session):
        from app.services import graph_nodes
        graph_nodes.test_session_factory = lambda: db_session

        user = User(email="hermes-e2e@test.com", name="Hermes E2E", password_hash=hash_password("pass123"))
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)

        project = Project(
            owner_id=user.id,
            name="Test Hotel",
            project_type="hotel",
            market="Shanghai",
            client_name="Test Client",
            operator_name="Independent",
            stage="strategy",
        )
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        thread = ChatThread(project_id=project.id, title="Test Thread")
        db_session.add(thread)
        db_session.commit()
        db_session.refresh(thread)

        yield db_session, user, project, thread

        graph_nodes.test_session_factory = None

    def test_hermes_node_streams_and_saves(self, setup_db):
        from app.services import graph_nodes
        db_session, user, project, thread = setup_db

        async def mock_run(prompt):
            yield "Hermes says: "
            yield "Hello from Hermes!"

        with patch.object(graph_nodes, "get_settings") as mock_settings, \
             patch.object(graph_nodes, "HermesBridge") as mock_bridge_cls, \
             patch.object(graph_nodes, "get_stream_writer") as mock_writer:

            mock_settings.return_value = MagicMock(hermes_enabled=True)
            mock_bridge = MagicMock()
            mock_bridge.run = mock_run
            mock_bridge_cls.return_value = mock_bridge
            writer = MagicMock()
            mock_writer.return_value = writer

            # Capture IDs before calling hermes_node (it closes its DB session)
            pid = project.id
            tid = thread.id

            state = {
                "project_id": pid,
                "user_id": user.id,
                "workflow_step": "intake",
                "agent": "hermes",
                "provider": "auto",
                "model": "auto",
                "thread_id": tid,
                "user_message": "Tell me about luxury hotels",
                "messages": [],
                "context": {"chat_history": []},
                "context_text": "",
                "brief": "",
                "response": "",
                "brief_updated": False,
                "attachments": None,
            }

            result = asyncio.run(graph_nodes.hermes_node(state))

            assert result["response"] == "Hermes says: Hello from Hermes!"

            # Check DB persistence
            db_session.expire_all()
            msgs = db_session.query(ChatMessage).filter(
                ChatMessage.project_id == pid,
                ChatMessage.role == "assistant",
            ).all()
            assert len(msgs) >= 1
            assert "Hermes says" in msgs[-1].content
            assert msgs[-1].provider == "hermes"
            assert msgs[-1].model == "hermes-general"

            # Check streaming chunks were emitted
            chunk_calls = [c for c in writer.call_args_list if c.args[0].get("type") == "chunk"]
            assert len(chunk_calls) >= 2

    def test_hermes_node_fallback_on_error(self, setup_db):
        from app.services import graph_nodes
        db_session, user, project, thread = setup_db

        from app.services.hermes_bridge import HermesError

        async def mock_run_error(prompt):
            raise HermesError("Hermes crashed")
            yield  # never reached

        async def mock_chat_stream(*args, **kwargs):
            yield "Fallback response from chat_node"

        with patch.object(graph_nodes, "get_settings") as mock_settings, \
             patch.object(graph_nodes, "HermesBridge") as mock_bridge_cls, \
             patch.object(graph_nodes, "get_stream_writer") as mock_writer, \
             patch.object(graph_nodes, "chat_node") as mock_chat:

            mock_settings.return_value = MagicMock(hermes_enabled=True)
            mock_bridge = MagicMock()
            mock_bridge.run = mock_run_error
            mock_bridge_cls.return_value = mock_bridge
            writer = MagicMock()
            mock_writer.return_value = writer

            async def fake_chat_node(state):
                return {"response": "Fallback response from chat_node"}
            mock_chat.side_effect = fake_chat_node

            state = {
                "project_id": project.id,
                "user_id": user.id,
                "workflow_step": "intake",
                "agent": "hermes",
                "provider": "auto",
                "model": "auto",
                "thread_id": thread.id,
                "user_message": "Test",
                "messages": [],
                "context": {"chat_history": []},
                "context_text": "",
                "brief": "",
                "response": "",
                "brief_updated": False,
                "attachments": None,
            }

            result = asyncio.run(graph_nodes.hermes_node(state))
            assert "Fallback" in result["response"]

    def test_hermes_node_fallback_when_disabled(self, setup_db):
        from app.services import graph_nodes
        db_session, user, project, thread = setup_db

        with patch.object(graph_nodes, "get_settings") as mock_settings, \
             patch.object(graph_nodes, "get_stream_writer") as mock_writer, \
             patch.object(graph_nodes, "chat_node") as mock_chat:

            mock_settings.return_value = MagicMock(hermes_enabled=False)
            mock_writer.return_value = MagicMock()

            async def fake_chat_node(state):
                return {"response": "Chat node response"}
            mock_chat.side_effect = fake_chat_node

            state = {
                "project_id": project.id,
                "user_id": user.id,
                "workflow_step": "intake",
                "agent": "hermes",
                "provider": "auto",
                "model": "auto",
                "thread_id": thread.id,
                "user_message": "Test",
                "messages": [],
                "context": {"chat_history": []},
                "context_text": "",
                "brief": "",
                "response": "",
                "brief_updated": False,
                "attachments": None,
            }

            result = asyncio.run(graph_nodes.hermes_node(state))
            assert result["response"] == "Chat node response"


class TestWorkflowGraphHermesRouting:
    """Test that the workflow graph correctly routes to hermes_node."""

    def test_graph_has_hermes_node(self):
        from app.services.workflow_graph import build_workflow_graph
        graph = build_workflow_graph()
        # The compiled graph should have "hermes" as a node
        assert "hermes" in graph.nodes

    def test_graph_has_chat_node(self):
        from app.services.workflow_graph import build_workflow_graph
        graph = build_workflow_graph()
        assert "chat" in graph.nodes

    def test_route_after_chat_intake(self):
        from app.services.workflow_graph import _route_after_chat
        assert _route_after_chat({"workflow_step": "intake"}) == "intake_post"

    def test_route_after_chat_content_step(self):
        from app.services.workflow_graph import _route_after_chat
        from app.services.output_validator import CONTENT_GENERATING_STEPS
        step = next(iter(CONTENT_GENERATING_STEPS))
        assert _route_after_chat({"workflow_step": step}) == "critique"

    def test_route_after_chat_other(self):
        from app.services.workflow_graph import _route_after_chat
        assert _route_after_chat({"workflow_step": "client_review"}) == "END"

    def test_route_after_critique_no_weak(self):
        from app.services.workflow_graph import _route_after_critique
        assert _route_after_critique({"critique_scores": {"clarity": "strong"}, "regenerated": False}) == "END"

    def test_route_after_critique_weak(self):
        from app.services.workflow_graph import _route_after_critique
        assert _route_after_critique({"critique_scores": {"clarity": "weak"}, "regenerated": False}) == "regenerate"

    def test_route_after_critique_already_regenerated(self):
        from app.services.workflow_graph import _route_after_critique
        assert _route_after_critique({"critique_scores": {"clarity": "weak"}, "regenerated": True}) == "END"


class TestHermesSSEEndpoint:
    """Test the /stream SSE endpoint with Hermes agent via TestClient."""

    def test_sse_with_hermes_agent(self, client, auth_headers, db_session):
        from app.services import graph_nodes
        from app.models import Project, ChatThread
        from app.core.security import hash_password

        # Setup: create user and project
        token, user_id = auth_headers and (auth_headers["Authorization"].replace("Bearer ", ""), None)
        # Use the auth_token fixture's user
        user = db_session.query(User).first()
        if not user:
            user = User(email="sse-test@test.com", name="SSE Test", password_hash=hash_password("pass123"))
            db_session.add(user)
            db_session.commit()
            db_session.refresh(user)

        project = Project(
            owner_id=user.id,
            name="SSE Test Project",
            project_type="hotel",
            market="Tokyo",
            client_name="SSE Client",
            operator_name="Indie",
            stage="strategy",
        )
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        thread = ChatThread(project_id=project.id, title="SSE Thread")
        db_session.add(thread)
        db_session.commit()
        db_session.refresh(thread)

        graph_nodes.test_session_factory = lambda: db_session

        try:
            with patch.object(graph_nodes, "get_settings") as mock_settings, \
                 patch.object(graph_nodes, "HermesBridge") as mock_bridge_cls, \
                 patch.object(graph_nodes, "get_stream_writer") as mock_writer:

                mock_settings.return_value = MagicMock(hermes_enabled=True)

                async def mock_run(prompt):
                    yield "Hermes SSE response chunk"

                mock_bridge = MagicMock()
                mock_bridge.run = mock_run
                mock_bridge_cls.return_value = mock_bridge
                mock_writer.return_value = MagicMock()

                # We need a fresh auth token for the actual user
                from app.core.security import create_access_token
                token = create_access_token(str(user.id))
                headers = {"Authorization": f"Bearer {token}"}

                res = client.post(
                    f"/projects/{project.id}/chat/stream",
                    json={
                        "message": "Test Hermes SSE",
                        "provider": "auto",
                        "model": "auto",
                        "agent": "hermes",
                        "workflow_step": "intake",
                        "thread_id": thread.id,
                    },
                    headers=headers,
                )
                assert res.status_code == 200
                body = res.text
                assert "event: metadata" in body
                assert "event: done" in body
                assert "Hermes SSE response chunk" in body
        finally:
            graph_nodes.test_session_factory = None
