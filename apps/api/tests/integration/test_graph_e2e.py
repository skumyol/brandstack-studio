"""
Integration tests for the LangGraph workflow graph with real LLM calls.

Tests the full graph pipeline: retrieve_context → save_user_message → chat → intake_post
using real provider API keys.
"""
import pytest
import asyncio

from app.services.workflow_graph import build_workflow_graph
from app.models import ChatMessage


@pytest.mark.integration
class TestGraphEndToEnd:
    """Test the LangGraph workflow graph with real LLM providers."""

    @pytest.mark.asyncio
    async def test_graph_streams_and_saves(self, db_session, user_with_keys, project_with_brief):
        user, _ = user_with_keys
        provider, model, _ = _get_provider_info()

        graph = build_workflow_graph()

        initial_state = {
            "project_id": project_with_brief.id,
            "user_id": user.id,
            "workflow_step": "intake",
            "agent": "brand_strategist",
            "provider": provider,
            "model": model,
            "thread_id": 0,
            "user_message": "We're building a 100-key luxury hotel in Shanghai. Who are the target guests?",
            "messages": [],
            "context": {},
            "context_text": "",
            "brief": "",
            "response": "",
            "brief_updated": False,
            "attachments": None,
        }

        # Stream and collect chunks
        chunks = []
        final_state = None
        async for mode, data in graph.astream(
            initial_state,
            config={"configurable": {"thread_id": "test-intake"}},
            stream_mode=["custom", "values"],
        ):
            if mode == "custom" and data.get("type") == "chunk":
                chunks.append(data["text"])
            elif mode == "values":
                final_state = data

        # Verify streaming worked
        assert len(chunks) > 0, "No chunks were streamed"
        response = "".join(chunks)
        assert len(response) > 50, f"Response too short: {response[:200]}"

        # Verify final state has response
        assert final_state is not None
        assert final_state.get("response", "") == response

        # Verify messages were saved to DB
        messages = db_session.query(ChatMessage).filter(
            ChatMessage.project_id == project_with_brief.id,
        ).all()
        assert len(messages) >= 2, f"Expected at least 2 messages, got {len(messages)}"
        assert any(m.role == "user" for m in messages)
        assert any(m.role == "assistant" for m in messages)

    @pytest.mark.asyncio
    async def test_graph_non_intake_skips_brief_extraction(self, db_session, user_with_keys, project_with_brief):
        """Non-intake steps should skip brief auto-extraction."""
        user, _ = user_with_keys
        provider, model, _ = _get_provider_info()

        graph = build_workflow_graph()

        initial_state = {
            "project_id": project_with_brief.id,
            "user_id": user.id,
            "workflow_step": "positioning",
            "agent": "brand_strategist",
            "provider": provider,
            "model": model,
            "thread_id": 0,
            "user_message": "What is the core positioning idea?",
            "messages": [],
            "context": {},
            "context_text": "",
            "brief": "",
            "response": "",
            "brief_updated": False,
            "attachments": None,
        }

        final_state = None
        async for mode, data in graph.astream(
            initial_state,
            config={"configurable": {"thread_id": "test-positioning"}},
            stream_mode=["custom", "values"],
        ):
            if mode == "values":
                final_state = data

        assert final_state is not None
        assert final_state.get("brief_updated") is False
        assert len(final_state.get("response", "")) > 20

    def test_graph_sse_endpoint(self, client, auth_headers, project_with_brief):
        """Test the /stream SSE endpoint with real LLM via TestClient."""
        provider, model, _ = _get_provider_info()

        res = client.post(
            f"/projects/{project_with_brief.id}/chat/stream",
            json={
                "message": "Tell me about luxury hotel branding in 2 sentences.",
                "provider": provider,
                "model": model,
                "agent": "brand_strategist",
                "workflow_step": "intake",
                "thread_id": 0,
            },
            headers=auth_headers,
        )
        assert res.status_code == 200, f"Status {res.status_code}: {res.text[:500]}"
        body = res.text
        # Should contain SSE events
        assert "event: metadata" in body
        assert "event: chunk" in body
        assert "event: done" in body
        assert "full_response" in body


def _get_provider_info():
    from tests.integration.conftest import get_first_available_provider
    provider, model, key = get_first_available_provider()
    return provider, model, key
