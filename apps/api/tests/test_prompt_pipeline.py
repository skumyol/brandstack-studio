"""Chat prompt pipeline: step playbooks, prompt overrides, proportional validation."""
from app.services.output_validator import looks_like_deliverable, validate_reply
from app.services.prompt_overrides import get_active_step_override
from app.services.prompts import (
    STEP_INSTRUCTIONS,
    WORKFLOW_STEPS,
    build_brainstorm_prompt,
    build_chat_prompt,
    load_step_playbook,
)
from app.services.workflow_graph import _route_after_chat

LONG_POSITIONING = "# Brand Positioning\n\n## Positioning Routes\n\n" + "\n".join(
    f"### Route {c}\n- Core idea: a specific territory the project can own, grounded in site truth.\n" * 3
    for c in "ABC"
)


class TestStepPlaybooks:
    def test_every_workflow_step_has_a_playbook(self):
        missing = [key for key, _ in WORKFLOW_STEPS if not load_step_playbook(key)]
        assert missing == []

    def test_playbook_has_process_quality_bar_and_format(self):
        playbook = load_step_playbook("positioning")
        assert "Process:" in playbook
        assert "Quality bar:" in playbook
        # The fenced deliverable format must survive intact (it contains ## headings)
        assert "## 5. Positioning Statement" in playbook
        assert "GENERATED" not in playbook

    def test_unknown_or_unsafe_step_has_no_playbook(self):
        assert load_step_playbook("../../etc/passwd") == ""
        assert load_step_playbook("nonexistent_step") == ""

    def test_step_instructions_are_clean_sentences(self):
        for key, text in STEP_INSTRUCTIONS.items():
            assert ".." not in text, key
            assert not text.endswith(":."), key

    def test_chat_prompt_includes_playbook_and_house_style(self):
        system = build_chat_prompt("Harbour", "hotel", "Brief", "brand_strategist", "positioning", "Routes?")[0]["content"]
        assert "Quality bar:" in system
        assert "Positioning Routes" in system
        assert "sanctuary" in system  # banned-language list reaches the model


class TestChatPromptContext:
    def test_brief_not_duplicated_when_full_context_has_it(self):
        full = "## Project Brief\nA 120-key harbour hotel\n\n## Saved Outputs\nNone"
        system = build_chat_prompt("Harbour", "hotel", "A 120-key harbour hotel", "brand_strategist",
                                   "positioning", "Hi", full_context=full)[0]["content"]
        assert system.count("A 120-key harbour hotel") == 1

    def test_brief_included_without_full_context(self):
        system = build_chat_prompt("Harbour", "hotel", "A 120-key harbour hotel", "brand_strategist",
                                   "positioning", "Hi")[0]["content"]
        assert "A 120-key harbour hotel" in system

    def test_step_override_is_layered_last(self):
        system = build_chat_prompt("Harbour", "hotel", "", "brand_strategist", "naming", "Names",
                                   step_override="Always include Cantonese readings.")[0]["content"]
        assert "Always include Cantonese readings." in system
        assert system.index("Always include Cantonese readings.") > system.index("Quality bar:")

    def test_blank_override_adds_nothing(self):
        system = build_chat_prompt("Harbour", "hotel", "", "brand_strategist", "naming", "Names",
                                   step_override="   ")[0]["content"]
        assert "Studio instructions for this step" not in system


class TestPromptOverrides:
    def test_active_override_resolved_from_api(self, client, auth_headers, auth_token, db_session):
        _, user_id = auth_token
        for content in ("v1 instructions", "v2 instructions"):
            res = client.post("/prompt-templates", headers=auth_headers,
                              json={"name": "Naming", "key": "naming", "content": content})
            assert res.status_code == 200
        assert get_active_step_override(db_session, user_id, "naming") == "v2 instructions"
        assert get_active_step_override(db_session, user_id, "positioning") == ""

    def test_inactive_override_ignored(self, client, auth_headers, auth_token, db_session):
        _, user_id = auth_token
        res = client.post("/prompt-templates", headers=auth_headers,
                          json={"name": "Story", "key": "brand_story", "content": "Use first person."})
        client.patch(f"/prompt-templates/{res.json()['id']}", headers=auth_headers, json={"is_active": False})
        assert get_active_step_override(db_session, user_id, "brand_story") == ""


class TestProportionalValidation:
    def test_short_reply_is_not_a_deliverable(self):
        assert not looks_like_deliverable("Route B is stronger: it is grounded in the harbour.", "positioning")
        assert looks_like_deliverable(LONG_POSITIONING, "positioning")

    def test_short_reply_gets_no_missing_sections(self):
        result = validate_reply("positioning", "Route B is stronger because it owns the harbour.")
        assert result.missing_sections == [] and result.errors == []

    def test_short_reply_still_flags_banned_language(self):
        result = validate_reply("brand_story", "Think of it as a sanctuary by the sea.")
        assert any("sanctuary" in w for w in result.warnings)

    def test_banned_language_matches_whole_words_only(self):
        assert validate_reply("brand_story", "We haven't tested the name with guests yet.").warnings == []
        result = validate_reply("brand_story", "A quiet haven where we delve into the Tapestry of the street.")
        flagged = " ".join(result.warnings)
        assert "haven" in flagged and "delve" in flagged and "tapestry" in flagged

    def test_markdown_deck_outline_is_valid(self):
        rows = "\n".join(f"| {i} | Slide {i} | Message {i} | Visual | No |" for i in range(1, 7))
        deck = ("# Deck Outline\n\n## Presentation Objective\nAlign on positioning.\n\n## Recommended Structure\n\n"
                "| Page | Title | Key Message | Suggested Visual | Decision Needed |\n|---|---|---|---|---|\n" + rows
                + "\n\n## Opening Script\n" + "We are here to choose one route. " * 10)
        result = validate_reply("deck_outline", deck)
        assert result.errors == [] and result.missing_sections == []

    def test_email_without_headings_is_valid(self):
        email = "Subject: Positioning review\n\nHi Ana,\n\nPlease review the attached routes by Friday.\n\nBest,\nSam"
        result = validate_reply("client_email", email)
        assert result.errors == [] and result.missing_sections == []

    def test_conversational_reply_skips_self_critique(self):
        assert _route_after_chat({"workflow_step": "positioning", "response": "Yes, go with B."}) == "END"
        assert _route_after_chat({"workflow_step": "positioning", "response": LONG_POSITIONING}) == "critique"

    def test_analytical_answer_does_not_become_a_full_deliverable_when_long(self):
        question = 'Which names have pronunciation risks?'
        response = '# Pronunciation risks\n\n' + ('Quay is commonly read as key, so explain it on first mention.\n' * 15)
        assert _route_after_chat({'workflow_step': 'naming', 'user_message': question, 'response': response}) == 'END'
        result = validate_reply('naming', response, user_message=question)
        assert result.errors == [] and result.missing_sections == []

    def test_question_requesting_a_full_deliverable_still_gets_reviewed(self):
        assert _route_after_chat({'workflow_step': 'positioning', 'user_message': 'Can you draft the full positioning?', 'response': LONG_POSITIONING}) == 'critique'

    async def test_slow_automatic_review_is_cancelled_and_preserves_the_draft(self, client, auth_headers, auth_token, db_session, monkeypatch):
        import asyncio
        from sqlalchemy.orm import sessionmaker
        from app.core.config import get_settings
        from app.services import graph_nodes
        from app.services.model_router import ModelRouter
        project = client.post('/projects', headers=auth_headers, json={'name': 'Review deadline'}).json()
        monkeypatch.setattr(graph_nodes, 'test_session_factory', sessionmaker(bind=db_session.get_bind()))
        events = []
        monkeypatch.setattr(graph_nodes, 'get_stream_writer', lambda: events.append)
        monkeypatch.setattr(get_settings(), 'auto_critique_timeout_sec', 0.01)
        cancelled = []
        async def stalled(*args, **kwargs):
            try:
                await asyncio.sleep(5)
            finally:
                cancelled.append(True)
        monkeypatch.setattr(ModelRouter, 'complete', stalled)
        state = {'project_id': project['id'], 'user_id': auth_token[1], 'provider': 'mock', 'model': 'mock-brandstack', 'response': LONG_POSITIONING}
        result = await graph_nodes.critique_node(state)
        assert result == {'critique_scores': {}, 'critique_content': ''}
        assert state['response'] == LONG_POSITIONING and cancelled == [True]
        assert any('timed out' in event.get('message', '') for event in events)
        assert any(event.get('type') == 'critique' and event.get('status') == 'timed_out' and not event['scores'] for event in events)

    async def test_incomplete_review_scores_are_not_presented_as_valid(self, client, auth_headers, auth_token, db_session, monkeypatch):
        from sqlalchemy.orm import sessionmaker
        from app.services import graph_nodes
        from app.services.model_router import ModelRouter
        project = client.post('/projects', headers=auth_headers, json={'name': 'Review completeness'}).json()
        monkeypatch.setattr(graph_nodes, 'test_session_factory', sessionmaker(bind=db_session.get_bind()))
        events = []
        monkeypatch.setattr(graph_nodes, 'get_stream_writer', lambda: events.append)
        async def incomplete(*args, **kwargs):
            return '- Strategic logic: Strong'
        monkeypatch.setattr(ModelRouter, 'complete', incomplete)
        result = await graph_nodes.critique_node({'project_id': project['id'], 'user_id': auth_token[1], 'provider': 'mock', 'model': 'mock-brandstack', 'response': LONG_POSITIONING})
        assert result['critique_scores'] == {}
        assert any(event.get('status') == 'invalid' and event.get('scores') == {} for event in events)


class TestBrainstormPrompt:
    def test_history_sent_as_turns(self):
        history = [{"role": "user", "content": "Harbour hotel idea"}, {"role": "assistant", "content": "Tell me more"}]
        messages = build_brainstorm_prompt("Harbour", "hotel", "It has a ferry pier", history)
        assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
        assert messages[-1]["content"] == "It has a ferry pier"
        assert "brainstorm" in messages[0]["content"].lower()


class TestStepGuidance:
    def _project(self, client, auth_headers):
        res = client.post("/projects", headers=auth_headers, json={"name": "Harbour", "project_type": "hotel"})
        assert res.status_code in (200, 201), res.text
        return res.json()["id"]

    def test_guidance_follows_viewed_step(self, client, auth_headers):
        pid = self._project(client, auth_headers)
        data = client.get(f"/projects/{pid}/next-step?step=naming", headers=auth_headers).json()
        assert data["step_key"] == "naming"
        assert any("naming" in s.lower() or "names" in s.lower() for s in data["suggestions"])

    def test_unknown_step_falls_back_to_active(self, client, auth_headers):
        pid = self._project(client, auth_headers)
        default = client.get(f"/projects/{pid}/next-step", headers=auth_headers).json()
        data = client.get(f"/projects/{pid}/next-step?step=bogus", headers=auth_headers).json()
        assert data["step_key"] == default["step_key"]

    def test_tips_are_separate_from_prompts(self, client, auth_headers):
        pid = self._project(client, auth_headers)
        data = client.get(f"/projects/{pid}/next-step?step=positioning", headers=auth_headers).json()
        assert any("brief" in t.lower() for t in data["tips"])
        assert not any(s.startswith("No project brief") for s in data["suggestions"])


class TestToolGating:
    def test_deliverable_requests_stream_without_tools(self):
        from app.services.tools import wants_tools
        for msg in ("Define 2–4 audience segments by motivation and decision trigger, ranked.",
                    "Develop 3 positioning routes and recommend one.", "Make this sharper"):
            assert not wants_tools(msg), msg

    def test_research_requests_get_tools(self):
        from app.services.tools import wants_tools
        for msg in ("Research hotels in Kennedy Town", "What did we do on past projects for retail?",
                    "Analyze the attached PDF", "Find examples of heritage conversions", "latest F&B trends in HK"):
            assert wants_tools(msg), msg

    def test_tool_results_folded_into_last_user_turn(self):
        from app.services.tools import with_tool_results
        messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "Research X"}]
        out = with_tool_results(messages, [{"tool": "web_search", "args": {"query": "X"}, "result": "R1"}])
        assert out[-1]["role"] == "user" and "R1" in out[-1]["content"] and "web_search" in out[-1]["content"]
        assert messages[-1]["content"] == "Research X"  # original untouched
        assert all(m["role"] != "tool" for m in out)
