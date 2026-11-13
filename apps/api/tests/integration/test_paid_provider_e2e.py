"""
Paid-provider release check: brainstorm, chat with self-critique, output
critique, and fallback — each must reach a real provider and leave a
correctly attributed usage record (the billing trail).

Spends a small amount on whichever keys are in .env. Skipped without keys.
Run with:  cd apps/api && uv run pytest tests/integration/test_paid_provider_e2e.py -m integration -v
"""
import pytest

from app.core.security import encrypt_secret
from app.models import OutputDocument, ProviderKey, UsageRecord
from app.services.model_router import FALLBACK_CHAIN, ModelRouter
from app.services.output_validator import looks_like_deliverable
from app.services.prompts import validate_critique_scores
from tests.integration.conftest import _AVAILABLE_PROVIDERS, get_first_available_provider

pytestmark = [pytest.mark.integration, pytest.mark.skipif(not _AVAILABLE_PROVIDERS, reason='A real provider key is required')]

REAL_PROVIDERS = set(_AVAILABLE_PROVIDERS)


def _usage(db_session, **filters):
    db_session.expire_all()
    return db_session.query(UsageRecord).filter_by(**filters).all()


def _assert_sse_completed(body: str):
    assert "event: chunk" in body, body[:500]
    assert "event: done" in body, body[:500]
    assert 'event: error' not in body, body[:500]
    assert "All providers failed" not in body, body[:500]


def test_brainstorm_stream_reaches_provider_and_is_billed(client, auth_headers, project_with_brief, db_session):
    provider, model, _ = get_first_available_provider()
    res = client.post(
        f"/projects/{project_with_brief.id}/chat/brainstorm/stream",
        json={"message": "Three naming territories for a quiet Shanghai hotel, one line each.",
              "provider": provider, "model": model, "agent": "brainstorm", "workflow_step": "brainstorm", "thread_id": 0},
        headers=auth_headers,
    )
    assert res.status_code == 200, res.text[:500]
    _assert_sse_completed(res.text)
    [record] = _usage(db_session, project_id=project_with_brief.id, workflow_step="brainstorm")
    assert record.provider in REAL_PROVIDERS
    assert record.input_tokens > 0 and record.output_tokens > 0


def test_content_step_chat_runs_self_critique_and_bills_each_call(client, auth_headers, project_with_brief, db_session, tmp_path):
    res = client.post(
        f"/projects/{project_with_brief.id}/chat/stream",
        json={"message": "Draft the full positioning deliverable for this hotel in 220–280 words. Use Markdown headings for two distinct routes, audience tension, evidence/assumptions, recommendation and next steps. Ground both routes in the brief rather than generic luxury claims.",
              "provider": 'auto', "model": 'auto', "agent": "brand_strategist", "workflow_step": "positioning", "thread_id": 0},
        headers=auth_headers,
    )
    (tmp_path / 'positioning-stream.sse').write_text(res.text, encoding='utf-8')
    assert res.status_code == 200, res.text[:500]
    _assert_sse_completed(res.text)
    import json
    event = ''
    draft = []
    reviews = []
    initial_draft = True
    for line in res.text.splitlines():
        if line.startswith('event: '):
            event = line[7:]
        elif line.startswith('data: '):
            data = json.loads(line[6:])
            if event == 'chunk' and initial_draft:
                draft.append(data['text'])
            elif event == 'critique':
                reviews.append(data)
        if event == 'regenerate':
            initial_draft = False
    assert looks_like_deliverable(''.join(draft), 'positioning'), 'The live gate must exercise a full deliverable, not a conversational reply'
    assert reviews, "A full positioning deliverable must reach automatic review"
    assert reviews[0].get('status') == 'complete', reviews[0]
    assert not validate_critique_scores(reviews[0]['scores']), reviews[0]
    records = _usage(db_session, project_id=project_with_brief.id)
    steps = [r.workflow_step for r in records]
    assert "positioning" in steps and "critique" in steps, steps
    assert all(r.provider in REAL_PROVIDERS for r in records)


def test_output_critique_endpoint_is_billed(client, auth_headers, project_with_brief, db_session):
    provider, model, _ = get_first_available_provider()
    output = OutputDocument(project_id=project_with_brief.id, title="Positioning", output_type="positioning",
                            content_markdown="# Route A\n\nThe neighbourhood's living room.\n\n# Route B\n\nA quiet return.")
    db_session.add(output)
    db_session.commit()
    res = client.post(f"/outputs/{output.id}/critique", json={"provider": provider, "model": model, "mode": "red_team"}, headers=auth_headers)
    assert res.status_code == 200, res.text[:500]
    assert not res.json()["content_markdown"].startswith("All providers failed")
    [record] = _usage(db_session, project_id=project_with_brief.id, workflow_step="critique")
    assert record.provider in REAL_PROVIDERS


async def test_fallback_after_rejected_key_bills_the_provider_that_answered(db_session, user_with_keys):
    user, _ = user_with_keys
    if not any(p in REAL_PROVIDERS for p in FALLBACK_CHAIN):
        pytest.skip("needs a key for a fallback-chain provider (nvidia, openrouter or deepseek)")
    # A provider outside the fallback chain with a key the API will reject (401, no spend).
    db_session.add(ProviderKey(user_id=user.id, provider="openai", label="invalid", encrypted_api_key=encrypt_secret("sk-invalid-release-check"), default_model="gpt-4.1-mini"))
    db_session.commit()
    router = ModelRouter(db_session, user)
    text = await router.complete("openai", "gpt-4.1-mini", [{"role": "user", "content": "Reply with the word ready."}], usage={"agent": "release_check"})
    assert not text.startswith("All providers failed"), text
    assert router.last_provider in FALLBACK_CHAIN and router.last_provider != "openai"
    [record] = _usage(db_session, agent="release_check")
    assert record.provider == router.last_provider
