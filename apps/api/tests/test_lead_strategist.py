"""Lead Strategist: knowledge reaches the prompt; admin-chosen model applies."""
from app.models import Project, User
from app.services import knowledge as kn
from app.services.agent_roles import conversation_override, save_role_config
from app.services.context_retrieval import context_to_prompt_sections, retrieve_project_context


def _setup(client, auth_headers, db_session):
    pid = client.post("/projects", json={"name": "Lead", "project_type": "hotel"}, headers=auth_headers).json()["id"]
    return db_session.get(Project, pid), db_session.query(User).first()


def test_confirmed_and_open_knowledge_in_prompt(client, auth_headers, db_session):
    project, _ = _setup(client, auth_headers, db_session)
    kn.commit_patch(db_session, project, [{"op": "add", "subject": "positioning", "category": "decision",
                                           "content": "Territory B", "authority": "user_confirmed"}], base_revision=0)
    kn.commit_patch(db_session, project, [{"op": "add", "subject": "positioning", "category": "decision",
                                           "content": "Territory A", "source_type": "agent_inference"}],
                    base_revision=1, actor="memory_curator")
    ctx = retrieve_project_context(db_session, project, current_message="what next?")
    text = context_to_prompt_sections(ctx)
    assert "## Project Knowledge" in text
    assert "[DECISION/CONFIRMED] positioning: Territory B" in text
    assert "OPEN" in text and "Territory A" in text
    assert text.index("## Project Knowledge") < text.index("## Project Brief") if "## Project Brief" in text else True


def test_knowledge_survives_tight_budget(client, auth_headers, db_session):
    project, _ = _setup(client, auth_headers, db_session)
    kn.commit_patch(db_session, project, [{"op": "add", "subject": "constraint", "category": "constraint",
                                           "content": "Avoid conventional luxury"}], base_revision=0)
    ctx = retrieve_project_context(db_session, project, current_message="x")
    ctx["sources"] = "filler " * 50000
    text = context_to_prompt_sections(ctx, token_budget=3000)
    assert "Avoid conventional luxury" in text


def test_empty_knowledge_still_valid(client, auth_headers, db_session):
    project, _ = _setup(client, auth_headers, db_session)
    ctx = retrieve_project_context(db_session, project, current_message="hi")
    assert ctx["knowledge"] == ""


def test_conversation_override_rules(client, auth_headers, db_session):
    _, user = _setup(client, auth_headers, db_session)
    assert conversation_override(db_session, user, "auto", "auto", ["openrouter"]) is None  # default = auto
    save_role_config(db_session, user, "conversation_agent", provider="openrouter",
                     model="moonshotai/kimi-k3.1-pro", enabled=True, mode="apply")
    assert conversation_override(db_session, user, "auto", "auto", ["openrouter"]) == ("openrouter", "moonshotai/kimi-k3.1-pro")
    assert conversation_override(db_session, user, "openrouter", "x", ["openrouter"]) is None  # explicit pick wins
    assert conversation_override(db_session, user, "auto", "auto", ["deepseek"]) is None  # no key for provider
    save_role_config(db_session, user, "conversation_agent", provider="openrouter",
                     model="moonshotai/kimi-k3.1-pro", enabled=False, mode="apply")
    assert conversation_override(db_session, user, "auto", "auto", ["openrouter"]) is None
