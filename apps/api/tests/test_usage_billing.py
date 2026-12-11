"""Usage is billed for every LLM call, to the provider that actually answered."""
import json
import httpx
import pytest
from app.core.security import encrypt_secret
from app.models import ProviderKey, UsageRecord, User
from app.services import model_router as mr
from app.services.model_router import ModelRouter


class FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload
        self.text = json.dumps(payload)
        self.headers = {}

    def json(self):
        return self._payload


class FakeClient:
    """httpx.AsyncClient stand-in: the URL decides which provider fails."""
    failing_hosts: set[str] = set()
    calls: list[str] = []
    requests: list[tuple[str, dict]] = []

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, headers=None, json=None):
        FakeClient.calls.append(url)
        FakeClient.requests.append((url, json))
        if any(host in url for host in FakeClient.failing_hosts):
            return FakeResponse(503, {"error": "unavailable"})
        message = {"content": "A considered positioning route."}
        if json.get("tools"):
            message["tool_calls"] = [{"id": "t1", "function": {"name": "web_search", "arguments": '{"query": "boutique hotels"}'}}]
        return FakeResponse(200, {"choices": [{"message": message, "finish_reason": "stop"}]})


@pytest.fixture
def user_with_keys(db_session):
    user = User(email="billing@test.dev", name="Billing", password_hash="x")
    db_session.add(user)
    db_session.commit()
    for provider in ("openrouter", "nvidia"):
        db_session.add(ProviderKey(user_id=user.id, provider=provider, label=provider, encrypted_api_key=encrypt_secret("key"), default_model=""))
    db_session.commit()
    db_session.query(UsageRecord).delete()
    db_session.commit()
    return user


@pytest.fixture(autouse=True)
def fake_http(monkeypatch):
    FakeClient.failing_hosts = set()
    FakeClient.calls = []
    FakeClient.requests = []
    monkeypatch.setattr(mr.httpx, "AsyncClient", FakeClient)


async def test_complete_bills_the_requested_provider_with_context(db_session, user_with_keys):
    router = ModelRouter(db_session, user_with_keys)
    text = await router.complete("openrouter", "deepseek/deepseek-v4-pro-0813", [{"role": "user", "content": "Position this hotel."}],
                                 usage={"project_id": 7, "agent": "red_team_critic", "workflow_step": "critique"})
    assert text == "A considered positioning route."
    [record] = db_session.query(UsageRecord).all()
    assert (record.provider, record.model) == ("openrouter", "deepseek/deepseek-v4-pro-0813")
    assert (record.project_id, record.agent, record.workflow_step) == (7, "red_team_critic", "critique")
    assert record.input_tokens > 0 and record.output_tokens > 0


async def test_automatic_review_controls_do_not_leak_to_other_providers(db_session, user_with_keys):
    router = ModelRouter(db_session, user_with_keys)
    messages = [{'role': 'user', 'content': 'Score the draft.'}]
    await router.complete('openrouter', 'pinned-model', messages, max_tokens=1600, reasoning_effort='low')
    await router.complete('nvidia', 'pinned-model', messages, max_tokens=1600, reasoning_effort='low')
    first, second = [body for _, body in FakeClient.requests]
    assert first['model'] == second['model'] == 'pinned-model'
    assert first['reasoning'] == {'effort': 'low'} and first['max_tokens'] == 1600
    assert 'reasoning' not in second and second['max_tokens'] == 1600


async def test_complete_bills_the_fallback_provider_that_answered(db_session, user_with_keys):
    FakeClient.failing_hosts = {"openrouter.ai"}
    router = ModelRouter(db_session, user_with_keys)
    await router.complete("openrouter", "deepseek/deepseek-v4-pro-0813", [{"role": "user", "content": "Hello"}])
    [record] = db_session.query(UsageRecord).all()
    assert record.provider == "nvidia"
    assert record.model == mr.PROVIDER_DEFAULT_MODEL["nvidia"]
    assert (router.last_provider, router.last_model) == ("nvidia", mr.PROVIDER_DEFAULT_MODEL["nvidia"])


async def test_failed_complete_is_not_billed(db_session, user_with_keys):
    FakeClient.failing_hosts = {"openrouter.ai", "nvidia.com"}
    with pytest.raises(mr.ProviderUnavailableError):
        await ModelRouter(db_session, user_with_keys).complete("openrouter", "m", [{"role": "user", "content": "Hello"}])
    assert db_session.query(UsageRecord).count() == 0


async def test_tool_calling_round_trip_is_billed(db_session, user_with_keys):
    router = ModelRouter(db_session, user_with_keys)
    result = await router.complete_with_tools("openrouter", "m", [{"role": "user", "content": "Research"}], tools=[{"type": "function"}],
                                              usage={"project_id": 3, "agent": "brand_strategist", "workflow_step": "positioning"})
    assert result["tool_calls"][0]["name"] == "web_search"
    [record] = db_session.query(UsageRecord).all()
    assert (record.provider, record.project_id, record.workflow_step) == ("openrouter", 3, "positioning")
    assert record.output_tokens > 0


async def test_streamed_usage_is_billed_to_the_fallback_provider(db_session, user_with_keys, monkeypatch):
    async def fake_retry_stream(self, url, api_key, model, messages, **kwargs):
        if "openrouter.ai" in url:
            raise mr.ProviderError("down")
        yield "Streamed route."
    monkeypatch.setattr(ModelRouter, "_retry_stream", fake_retry_stream)
    router = ModelRouter(db_session, user_with_keys)
    messages = [{"role": "user", "content": "Brainstorm"}]
    text = "".join([c async for c in router.stream("openrouter", "m", messages)])
    assert "Streamed route." in text
    router.record_llm_usage("openrouter", "m", messages, text, project_id=1, agent="brainstorm", workflow_step="brainstorm")
    [record] = db_session.query(UsageRecord).all()
    assert record.provider == "nvidia"


async def test_hermes_usage_keeps_its_own_label(db_session, user_with_keys):
    router = ModelRouter(db_session, user_with_keys)
    await router.complete("openrouter", "m", [{"role": "user", "content": "Hello"}])
    router.record_llm_usage("hermes", "hermes-general", [{"role": "user", "content": "Hello"}], "Reply", project_id=1)
    assert {r.provider for r in db_session.query(UsageRecord).all()} == {"openrouter", "hermes"}


def test_usage_api_reports_cost_in_dollars(client, auth_headers, auth_token, db_session):
    """Regression: stored micro-cents leaked into the API as dollars ($404,737 for $0.04)."""
    from app.services.usage import record_usage
    _, user_id = auth_token
    db_session.query(UsageRecord).delete()
    db_session.commit()
    # deepseek-chat: 14c / 28c per 1M tokens. 1M in + 0 out = $0.14.
    record_usage(db_session, user_id, 1, "deepseek", "deepseek-chat",
                 input_tokens=1_000_000, output_tokens=0)
    db_session.commit()
    stats = client.get("/usage?days=365", headers=auth_headers).json()
    assert stats["total_cost_estimate"] == pytest.approx(0.14)
    assert stats["by_provider"]["deepseek"]["cost_estimate"] == pytest.approx(0.14)
    [record] = client.get("/usage/records", headers=auth_headers).json()
    assert record["cost_estimate"] == pytest.approx(0.14)


def test_critique_endpoint_records_usage(client, auth_headers, db_session):
    project = client.post("/projects", json={"name": "Morrow House"}, headers=auth_headers).json()
    output = client.post(f"/projects/{project['id']}/outputs", json={"title": "Route", "output_type": "positioning", "content_markdown": "A route."}, headers=auth_headers).json()
    db_session.query(UsageRecord).delete()
    db_session.commit()
    assert client.post(f"/outputs/{output['id']}/critique", json={"provider": "mock", "model": "mock-brandstack"}, headers=auth_headers).status_code == 200
    [record] = db_session.query(UsageRecord).all()
    assert (record.provider, record.workflow_step, record.project_id) == ("mock", "critique", project["id"])
