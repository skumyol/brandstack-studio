"""Tests for Phase 12 features: intent classification, Ask AI, prompt templates."""
import pytest
from fastapi.testclient import TestClient
from app.db.session import engine, SessionLocal
from app.models import PromptTemplate
from app.services.intent_classifier import classify_by_keywords


class TestIntentClassification:
    """Intent classification — keyword matching and API endpoint."""

    def test_keyword_naming(self):
        result = classify_by_keywords("I need help with naming our hotel brand")
        assert result is not None
        assert result[0] == "naming_director"
        assert result[1] == "naming"

    def test_keyword_critique(self):
        result = classify_by_keywords("Can you critique this positioning statement?")
        assert result is not None
        assert result[0] == "red_team_critic"
        assert result[1] == "critique"

    def test_keyword_client_email(self):
        result = classify_by_keywords("Write a client email summarizing our progress")
        assert result is not None
        assert result[0] == "client_partner"
        assert result[1] == "client_email"

    def test_keyword_experience(self):
        result = classify_by_keywords("Design the guest experience journey")
        assert result is not None
        assert result[0] == "experience_designer"
        assert result[1] == "experience_blueprint"

    def test_keyword_positioning(self):
        result = classify_by_keywords("Help us refine our positioning strategy")
        assert result is not None
        assert result[0] == "brand_strategist"
        assert result[1] == "positioning"

    def test_keyword_no_match(self):
        result = classify_by_keywords("xyz random abc text")
        assert result is None

    def test_keyword_bilingual_chinese(self):
        result = classify_by_keywords("帮我改进品牌命名方案")
        assert result is not None
        assert result[0] == "naming_director"

    def test_classify_endpoint_keywords(self, client, auth_headers):
        """POST /intent/classify with keyword-matchable message."""
        res = client.post(
            "/intent/classify",
            json={"message": "Help me with naming options", "current_step": "intake"},
            headers=auth_headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["agent"] == "naming_director"
        assert data["workflow_step"] == "naming"
        assert data["method"] == "keywords"

    def test_classify_endpoint_fallback(self, client, auth_headers):
        """POST /intent/classify with ambiguous message falls back to current step."""
        res = client.post(
            "/intent/classify",
            json={"message": "xyz qwerty", "current_step": "audience"},
            headers=auth_headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["method"] == "fallback"
        assert data["workflow_step"] == "audience"


class TestAskAI:
    """Ask AI on selected text endpoint."""

    def test_ask_ai_improve(self, client, auth_headers):
        res = client.post(
            "/outputs/ask-ai",
            json={"selected_text": "The hotel is nice.", "instruction": "improve"},
            headers=auth_headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert "response" in data
        assert len(data["response"]) > 0

    def test_ask_ai_default_instruction(self, client, auth_headers):
        res = client.post(
            "/outputs/ask-ai",
            json={"selected_text": "Generic brand text."},
            headers=auth_headers,
        )
        assert res.status_code == 200
        assert "response" in res.json()

    def test_ask_ai_shorten(self, client, auth_headers):
        res = client.post(
            "/outputs/ask-ai",
            json={
                "selected_text": "This is a very long piece of text that goes on and on about the brand.",
                "instruction": "shorten",
            },
            headers=auth_headers,
        )
        assert res.status_code == 200
        assert "response" in res.json()


class TestPromptTemplates:
    """Prompt template CRUD — version management for prompts."""

    def test_create_prompt_template(self, client, auth_headers):
        res = client.post(
            "/prompt-templates",
            json={"name": "Custom Chat Prompt", "key": "chat_brand_strategist", "content": "You are a custom strategist."},
            headers=auth_headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["name"] == "Custom Chat Prompt"
        assert data["key"] == "chat_brand_strategist"
        assert data["version"] == 1
        assert data["is_active"] is True

    def test_list_prompt_templates(self, client, auth_headers):
        # Create one first
        client.post(
            "/prompt-templates",
            json={"name": "Test Prompt", "key": "test_key", "content": "Test content"},
            headers=auth_headers,
        )
        res = client.get("/prompt-templates", headers=auth_headers)
        assert res.status_code == 200
        data = res.json()
        assert len(data) >= 1

    def test_list_prompt_templates_by_key(self, client, auth_headers):
        client.post(
            "/prompt-templates",
            json={"name": "Versioned Prompt", "key": "my_key", "content": "v1 content"},
            headers=auth_headers,
        )
        res = client.get("/prompt-templates?key=my_key", headers=auth_headers)
        assert res.status_code == 200
        data = res.json()
        assert all(d["key"] == "my_key" for d in data)

    def test_create_new_version_deactivates_old(self, client, auth_headers):
        # Create v1
        r1 = client.post(
            "/prompt-templates",
            json={"name": "Prompt v1", "key": "versioned_key", "content": "v1"},
            headers=auth_headers,
        )
        assert r1.json()["version"] == 1
        assert r1.json()["is_active"] is True

        # Create v2
        r2 = client.post(
            "/prompt-templates",
            json={"name": "Prompt v2", "key": "versioned_key", "content": "v2"},
            headers=auth_headers,
        )
        assert r2.json()["version"] == 2
        assert r2.json()["is_active"] is True

        # Verify v1 is deactivated
        res = client.get("/prompt-templates?key=versioned_key", headers=auth_headers)
        versions = {v["version"]: v for v in res.json()}
        assert versions[1]["is_active"] is False
        assert versions[2]["is_active"] is True

    def test_update_prompt_template(self, client, auth_headers):
        r = client.post(
            "/prompt-templates",
            json={"name": "Update Me", "key": "update_key", "content": "original"},
            headers=auth_headers,
        )
        template_id = r.json()["id"]

        res = client.patch(
            f"/prompt-templates/{template_id}",
            json={"name": "Updated Name", "content": "new content"},
            headers=auth_headers,
        )
        assert res.status_code == 200
        assert res.json()["name"] == "Updated Name"
        assert res.json()["content"] == "new content"

    def test_delete_prompt_template(self, client, auth_headers):
        r = client.post(
            "/prompt-templates",
            json={"name": "Delete Me", "key": "delete_key", "content": "bye"},
            headers=auth_headers,
        )
        template_id = r.json()["id"]

        res = client.delete(f"/prompt-templates/{template_id}", headers=auth_headers)
        assert res.status_code == 200

        # Verify deleted
        res = client.get("/prompt-templates?key=delete_key", headers=auth_headers)
        assert len(res.json()) == 0

    def test_activate_version_deactivates_others(self, client, auth_headers):
        # Create two versions
        r1 = client.post(
            "/prompt-templates",
            json={"name": "V1", "key": "switch_key", "content": "v1"},
            headers=auth_headers,
        )
        r2 = client.post(
            "/prompt-templates",
            json={"name": "V2", "key": "switch_key", "content": "v2"},
            headers=auth_headers,
        )

        # Activate v1
        res = client.patch(
            f"/prompt-templates/{r1.json()['id']}",
            json={"is_active": True},
            headers=auth_headers,
        )
        assert res.status_code == 200
        assert res.json()["is_active"] is True

        # Verify v2 is now deactivated
        all_templates = client.get("/prompt-templates?key=switch_key", headers=auth_headers).json()
        versions = {v["version"]: v for v in all_templates}
        assert versions[1]["is_active"] is True
        assert versions[2]["is_active"] is False
