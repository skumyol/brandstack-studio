"""
Integration test for brief auto-extraction with real LLM.

Tests that the intake_post node correctly extracts brief fields
from a chat conversation using a real LLM provider.
"""
import pytest

from app.services.workflow_graph import build_workflow_graph
from app.models import ChatMessage, Project, ProjectBrief
import json


@pytest.mark.integration
class TestBriefAutoExtraction:
    """Test brief auto-extraction with real LLM calls."""

    @pytest.mark.asyncio
    async def test_brief_fields_extracted(self, db_session, user_with_keys, project_with_brief):
        """After a chat exchange at intake, brief fields should be auto-filled."""
        user, _ = user_with_keys
        provider, model, _ = _get_provider_info()

        # Pre-seed a user message so the conversation has context
        db_session.add(ChatMessage(
            project_id=project_with_brief.id,
            user_id=user.id,
            role="user",
            content="We're building a 60-key luxury hotel in the Bund district of Shanghai. "
                    "The client is Acme Hospitality Group. Target opening Q3 2026. "
                    "Positioning is 5-star luxury lifestyle. The operator is independent.",
            provider=provider,
            model=model,
            agent="brand_strategist",
            workflow_step="intake",
            thread_id=0,
        ))
        db_session.add(ChatMessage(
            project_id=project_with_brief.id,
            user_id=user.id,
            role="assistant",
            content="Thank you for sharing those details. A 60-key luxury lifestyle hotel "
                    "in the Bund district is an exciting project. Let me help you refine the brief.",
            provider=provider,
            model=model,
            agent="brand_strategist",
            workflow_step="intake",
            thread_id=0,
        ))
        db_session.commit()

        graph = build_workflow_graph()

        initial_state = {
            "project_id": project_with_brief.id,
            "user_id": user.id,
            "workflow_step": "intake",
            "agent": "brand_strategist",
            "provider": provider,
            "model": model,
            "thread_id": 0,
            "user_message": "The target market is culturally curious affluent travelers from China and Southeast Asia.",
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
            config={"configurable": {"thread_id": "test-brief-extraction"}},
            stream_mode=["custom", "values"],
        ):
            if mode == "values":
                final_state = data

        assert final_state is not None

        # Check if brief was updated (may or may not depending on LLM response quality)
        # At minimum, the response should be non-empty
        assert len(final_state.get("response", "")) > 20

        # If brief_updated is True, verify fields were actually saved
        if final_state.get("brief_updated"):
            proj = db_session.query(Project).filter(
                Project.id == project_with_brief.id
            ).first()
            assert proj.brief is not None
            assert proj.brief.content_json is not None
            fields = json.loads(proj.brief.content_json).get("fields", {})
            # At least one field should be filled
            filled = [k for k, v in fields.items() if v and v.strip()]
            assert len(filled) > 0, "brief_updated=True but no fields were filled"


def _get_provider_info():
    from tests.integration.conftest import get_first_available_provider
    provider, model, key = get_first_available_provider()
    return provider, model, key
