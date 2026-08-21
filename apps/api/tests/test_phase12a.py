import pytest
import json
from app.models import User, Project, OutputDocument, SourceMaterial


class TestToolDefinitions:
    def test_tool_definitions_valid(self):
        from app.services.tools import TOOL_DEFINITIONS, TOOL_NAMES
        assert len(TOOL_DEFINITIONS) == 4
        for td in TOOL_DEFINITIONS:
            assert td["type"] == "function"
            assert td["function"]["name"] in TOOL_NAMES
            assert "description" in td["function"]
            assert "parameters" in td["function"]
        assert "web_search" in TOOL_NAMES
        assert "cross_project_search" in TOOL_NAMES
        assert "file_read" in TOOL_NAMES
        assert "vision_analyze" in TOOL_NAMES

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
