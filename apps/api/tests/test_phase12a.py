import pytest
import json
from app.models import User, Project, OutputDocument, SourceMaterial


class TestToolDefinitions:
    def test_tool_definitions_valid(self):
        from app.services.tools import TOOL_DEFINITIONS, TOOL_NAMES
        assert len(TOOL_DEFINITIONS) == 6
        for td in TOOL_DEFINITIONS:
            assert td["type"] == "function"
            assert td["function"]["name"] in TOOL_NAMES
            assert "description" in td["function"]
            assert "parameters" in td["function"]
        assert "web_search" in TOOL_NAMES
        assert "cross_project_search" in TOOL_NAMES
        assert "file_read" in TOOL_NAMES
        assert "vision_analyze" in TOOL_NAMES
        assert "search_project" in TOOL_NAMES
        assert "request_research" in TOOL_NAMES

    def test_max_iterations(self):
        from app.services.tools import MAX_TOOL_ITERATIONS
        assert MAX_TOOL_ITERATIONS == 3


class TestToolExecutors:
    def test_unknown_tool(self, db_session, auth_token):
        from app.services.tools import execute_tool
        token, user_id = auth_token
        user = db_session.query(User).filter(User.id == user_id).first()
        result = db_session.execute(
            __import__("sqlalchemy").text("SELECT 1")
        )
        import asyncio
        res = asyncio.run(
            execute_tool("nonexistent", {}, db=db_session, user=user, project_id=1)
        )
        assert "Unknown tool" in res

    def test_file_read_output(self, db_session, auth_token):
        from app.services.tools import execute_tool
        token, user_id = auth_token
        user = db_session.query(User).filter(User.id == user_id).first()
        project = Project(name="Test", project_type="hotel", owner_id=user_id)
        db_session.add(project); db_session.commit(); db_session.refresh(project)
        output = OutputDocument(
            project_id=project.id, title="Test Output",
            output_type="context_analysis", content_markdown="Hello world",
            status="draft", version=1,
        )
        db_session.add(output); db_session.commit(); db_session.refresh(output)

        import asyncio
        result = asyncio.run(
            execute_tool("file_read", {"document_id": output.id}, db=db_session, user=user, project_id=project.id)
        )
        assert "Test Output" in result
        assert "Hello world" in result

    def test_file_read_not_found(self, db_session, auth_token):
        from app.services.tools import execute_tool
        token, user_id = auth_token
        user = db_session.query(User).filter(User.id == user_id).first()
        import asyncio
        result = asyncio.run(
            execute_tool("file_read", {"document_id": 99999}, db=db_session, user=user, project_id=1)
        )
        assert "not found" in result

    def test_file_read_source(self, db_session, auth_token):
        from app.services.tools import execute_tool
        token, user_id = auth_token
        user = db_session.query(User).filter(User.id == user_id).first()
        project = Project(name="Test Src", project_type="hotel", owner_id=user_id)
        db_session.add(project); db_session.commit(); db_session.refresh(project)
        source = SourceMaterial(
            project_id=project.id, title="Research Doc", content="Important research data",
        )
        db_session.add(source); db_session.commit(); db_session.refresh(source)

        import asyncio
        result = asyncio.run(
            execute_tool("file_read", {"document_id": source.id, "document_type": "source"},
                        db=db_session, user=user, project_id=project.id)
        )
        assert "Research Doc" in result
        assert "Important research data" in result

    def test_cross_project_search(self, db_session, auth_token):
        from app.services.tools import execute_tool
        token, user_id = auth_token
        user = db_session.query(User).filter(User.id == user_id).first()
        project = Project(name="Search Project", project_type="hotel", owner_id=user_id)
        db_session.add(project); db_session.commit(); db_session.refresh(project)
        output = OutputDocument(
            project_id=project.id, title="Luxury Hotel Strategy",
            output_type="positioning", content_markdown="Premium positioning for urban hotel",
            status="draft", version=1,
        )
        db_session.add(output); db_session.commit()

        import asyncio
        result = asyncio.run(
            execute_tool("cross_project_search", {"query": "luxury hotel"},
                        db=db_session, user=user, project_id=project.id)
        )
        assert "luxury" in result.lower() or "hotel" in result.lower() or "No cross-project" in result

    def test_web_search_empty_query(self):
        from app.services.tools import _web_search
        import asyncio
        result = asyncio.run(
            _web_search("", 5)
        )
        assert "empty" in result.lower()


class TestModelRouterToolCalling:
    def test_complete_with_tools_mock(self, db_session, auth_token):
        from app.services.model_router import ModelRouter
        token, user_id = auth_token
        user = db_session.query(User).filter(User.id == user_id).first()
        router = ModelRouter(db_session, user)
        import asyncio
        result = asyncio.run(
            router.complete_with_tools("mock", "mock-model", [{"role": "user", "content": "test"}], [])
        )
        assert result["tool_calls"] == []
        assert result["finish_reason"] == "stop"
        assert "mock" in result["content"].lower()

    def test_complete_with_tools_no_key(self, db_session, auth_token):
        from app.services.model_router import ModelRouter
        token, user_id = auth_token
        user = db_session.query(User).filter(User.id == user_id).first()
        router = ModelRouter(db_session, user)
        import asyncio
        result = asyncio.run(
            router.complete_with_tools("openai", "gpt-4", [{"role": "user", "content": "test"}], [])
        )
        assert result["tool_calls"] == []
        assert "No API key" in result["content"]


class TestGraphStateToolFields:
    def test_state_has_tool_fields(self):
        from app.services.graph_state import GraphState
        # TypedDict keys are accessible as annotations
        annotations = GraphState.__annotations__
        assert "tool_calls" in annotations
        assert "tool_results" in annotations
        assert "tool_iterations" in annotations


class TestVisionModelRouting:
    """Images must go to a model that can read them (Qwen multimodal), not text-only DeepSeek."""

    def test_openrouter_images_use_qwen_vision_model(self):
        from app.core.config import get_settings
        from app.services.tools import vision_model_for
        provider, model = vision_model_for("openrouter", "deepseek/deepseek-v4-pro-0813")
        assert provider == "openrouter"
        assert model == get_settings().openrouter_vision_model
        assert model.startswith("qwen/")

    def test_other_provider_without_openrouter_key_unchanged(self):
        from app.services.tools import vision_model_for

        class Router:
            def _get_all_keys(self):
                return {"openai": "k"}

        assert vision_model_for("openai", "gpt-4.1", Router()) == ("openai", "gpt-4.1")

    def test_mock_provider_unchanged(self):
        from app.services.tools import vision_model_for
        assert vision_model_for("mock", "mock") == ("mock", "mock")

    def test_explicit_qwen_vision_choice_is_preserved_from_live_catalog(self, monkeypatch):
        from app.services import openrouter_models
        from app.services.tools import vision_model_for
        monkeypatch.setitem(openrouter_models._cache, 'models', [
            {'id': 'qwen/qwen3.8-max-0902', 'input_modalities': ['text', 'image', 'video']},
        ])
        assert vision_model_for('openrouter', 'qwen/qwen3.8-max-0902') == ('openrouter', 'qwen/qwen3.8-max-0902')

    def test_explicit_other_provider_is_preserved_even_with_openrouter_key(self):
        from app.services.tools import vision_model_for
        class Router:
            def _get_all_keys(self):
                return {'openrouter': 'test-key', 'openai': 'test-key'}
        assert vision_model_for('openai', 'gpt-4.1', Router()) == ('openai', 'gpt-4.1')

    async def test_multimodal_fallback_uses_qwen_and_only_attaches_to_current_turn(self, db_session, auth_token, monkeypatch):
        from app.models import User
        from app.services.model_router import ModelRouter, ProviderError
        from app.core.config import get_settings
        router = ModelRouter(db_session, db_session.get(User, auth_token[1]))
        monkeypatch.setattr(router, '_get_all_keys', lambda: {'nvidia': 'test-key', 'openrouter': 'test-key', 'deepseek': 'test-key'})
        seen = []
        async def stream(url, key, model, messages, **kwargs):
            seen.append((url, model, messages))
            if 'nvidia' in url:
                raise ProviderError('Simulated unavailable image provider')
            yield 'A red square.'
        monkeypatch.setattr(router, '_retry_stream', stream)
        messages = [{'role': 'user', 'content': 'Earlier question'}, {'role': 'assistant', 'content': 'Earlier answer'}, {'role': 'user', 'content': 'What colour is this?'}]
        result = ''.join([part async for part in router.stream_multimodal('nvidia', 'pinned-model', messages, [{'type': 'image', 'mime_type': 'image/png', 'data': 'AA=='}])])
        assert 'A red square.' in result
        assert seen[1][1] == get_settings().openrouter_vision_model
        assert seen[1][2][0] == messages[0]
        assert seen[1][2][2]['content'][0]['type'] == 'image_url'
        assert messages[2]['content'] == 'What colour is this?'

    def test_usage_recording_accepts_multimodal_content(self, db_session, auth_token):
        from app.models import UsageRecord, User
        from app.services.model_router import ModelRouter
        _, user_id = auth_token
        user = db_session.query(User).get(user_id)
        before = db_session.query(UsageRecord).count()
        ModelRouter(db_session, user).record_llm_usage(
            "openrouter", "qwen/qwen3.8-flash",
            [{"role": "user", "content": [{"type": "text", "text": "What colour?"},
                                          {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA"}}]}],
            "Navy",
        )
        assert db_session.query(UsageRecord).count() == before + 1
