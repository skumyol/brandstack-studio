"""Provider outages must be errors, never saved work or mixed-provider answers."""
import httpx
import pytest
from sqlalchemy.orm import sessionmaker
from app.models import ChatMessage, UsageRecord, User
from app.services import graph_nodes, model_router as mr


@pytest.fixture
def unavailable_provider(db_session, monkeypatch):
    monkeypatch.setattr(graph_nodes, 'test_session_factory', sessionmaker(bind=db_session.get_bind()))
    monkeypatch.setattr(mr.ModelRouter, '_get_all_keys', lambda self: {'openrouter': 'test-key'})
    async def fail(*args, **kwargs):
        raise mr.ProviderError('DO_NOT_LEAK_PROVIDER_DETAIL')
        yield
    monkeypatch.setattr(mr.ModelRouter, '_retry_stream', fail)
    original = httpx.AsyncClient
    transport = httpx.MockTransport(lambda request: httpx.Response(503, json={'error': 'DO_NOT_LEAK_PROVIDER_DETAIL'}))
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: original(transport=transport, **kwargs))


@pytest.mark.parametrize('path', ['stream', 'brainstorm/stream', 'multimodal/stream'])
def test_failed_stream_is_not_completed_saved_or_billed(client, auth_headers, db_session, monkeypatch, unavailable_provider, path):
    project = client.post('/projects', headers=auth_headers, json={'name': 'Provider outage'}).json()
    calls = []
    async def complete(*args, **kwargs):
        calls.append(True)
        return '{}'
    monkeypatch.setattr(mr.ModelRouter, 'complete', complete)
    response = client.post(f"/projects/{project['id']}/chat/{path}", headers=auth_headers, json={
        'message': 'Describe our guests', 'workflow_step': 'intake', 'provider': 'openrouter', 'model': 'test-model', 'attachments': [],
    })
    assert response.status_code == 200
    assert 'event: error' in response.text
    assert 'event: done' not in response.text
    assert 'DO_NOT_LEAK_PROVIDER_DETAIL' not in response.text
    assert db_session.query(ChatMessage).filter_by(project_id=project['id'], role='assistant').count() == 0
    assert db_session.query(UsageRecord).filter_by(project_id=project['id']).count() == 0
    assert calls == [], 'Failed generation must not extract a brief or critique an error message'


@pytest.mark.parametrize('operation', ['chat', 'critique'])
def test_failed_nonstreaming_generation_returns_upstream_error(client, auth_headers, db_session, unavailable_provider, operation):
    project = client.post('/projects', headers=auth_headers, json={'name': 'Provider outage'}).json()
    if operation == 'chat':
        url = f"/projects/{project['id']}/chat"
        body = {'message': 'A strategic question', 'workflow_step': 'naming', 'provider': 'openrouter', 'model': 'test-model'}
    else:
        output = client.post(f"/projects/{project['id']}/outputs", headers=auth_headers, json={'title': 'Direction', 'content_markdown': 'Original work.'}).json()
        url = f"/outputs/{output['id']}/critique"
        body = {'provider': 'openrouter', 'model': 'test-model'}
    response = client.post(url, headers=auth_headers, json=body)
    assert response.status_code == 502
    assert 'DO_NOT_LEAK_PROVIDER_DETAIL' not in response.text
    assert db_session.query(ChatMessage).filter_by(project_id=project['id'], role='assistant').count() == 0
    assert db_session.query(UsageRecord).filter_by(project_id=project['id']).count() == 0


@pytest.mark.parametrize('multimodal', [False, True])
async def test_partial_answer_cannot_be_combined_with_a_fallback(db_session, auth_token, monkeypatch, multimodal):
    router = mr.ModelRouter(db_session, db_session.get(User, auth_token[1]))
    monkeypatch.setattr(router, '_get_all_keys', lambda: {'openrouter': 'test-key', 'nvidia': 'test-key'})
    seen = []
    async def stream(url, key, model, messages, **kwargs):
        seen.append(url)
        yield 'An unfinished answer.'
        if 'openrouter.ai' in url:
            raise mr.ProviderError('Connection dropped after partial content')
        yield 'An unrelated fallback answer.'
    monkeypatch.setattr(router, '_retry_stream', stream)
    with pytest.raises(mr.ProviderError):
        messages = [{'role': 'user', 'content': 'Position this hotel'}]
        response = router.stream_multimodal('openrouter', 'test-model', messages, []) if multimodal else router.stream('openrouter', 'test-model', messages)
        async for _ in response:
            pass
    assert len(seen) == 1


@pytest.mark.parametrize('provider', ['openrouter', 'anthropic'])
async def test_connection_retry_cannot_duplicate_already_streamed_text(db_session, auth_token, monkeypatch, provider):
    router = mr.ModelRouter(db_session, db_session.get(User, auth_token[1]))
    attempts = []
    async def stream(*args, **kwargs):
        attempts.append(True)
        yield 'Already streamed.'
        if len(attempts) == 1:
            raise httpx.ReadTimeout('Simulated mid-answer disconnect')
    monkeypatch.setattr(router, '_openai_compatible_stream' if provider == 'openrouter' else '_anthropic_stream', stream)
    monkeypatch.setattr(mr, 'MAX_RETRIES', 2)
    monkeypatch.setattr(mr, 'INITIAL_BACKOFF', 0)
    with pytest.raises(mr.ProviderError):
        response = router._retry_stream('https://openrouter.ai/api/v1/chat/completions', 'test-key', 'test-model', []) if provider == 'openrouter' else router._retry_anthropic_stream('test-key', 'test-model', [])
        async for _ in response:
            pass
    assert len(attempts) == 1


@pytest.mark.parametrize('provider', ['openrouter', 'anthropic'])
async def test_clean_eof_without_provider_terminal_event_is_not_success(db_session, auth_token, monkeypatch, provider):
    import json
    router = mr.ModelRouter(db_session, db_session.get(User, auth_token[1]))
    event = {'choices': [{'delta': {'content': 'An unfinished answer'}}]} if provider == 'openrouter' else {'type': 'content_block_delta', 'delta': {'text': 'An unfinished answer'}}
    class Truncated(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield ('data: ' + json.dumps(event) + '\n\n').encode()
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: original(transport=httpx.MockTransport(lambda request: httpx.Response(200, stream=Truncated())), **kwargs))
    with pytest.raises(mr.ProviderError):
        response = router._retry_stream('https://openrouter.ai/api/v1/chat/completions', 'test-key', 'test-model', []) if provider == 'openrouter' else router._retry_anthropic_stream('test-key', 'test-model', [])
        async for _ in response:
            pass


@pytest.mark.parametrize('path', ['stream', 'brainstorm/stream', 'multimodal/stream'])
def test_fallback_is_metadata_not_answer_text_and_is_saved_with_actual_model(client, auth_headers, db_session, monkeypatch, path):
    import json
    from app.core.config import get_settings
    monkeypatch.setattr(graph_nodes, 'test_session_factory', sessionmaker(bind=db_session.get_bind()))
    monkeypatch.setattr(mr.ModelRouter, '_get_all_keys', lambda self: {'openai': 'test-key', 'openrouter': 'test-key'})
    async def stream(self, url, key, model, messages, **kwargs):
        if 'openai.com' in url:
            raise mr.ProviderError('Simulated unavailable primary')
        yield 'A verified fallback answer / 港畔.'
    monkeypatch.setattr(mr.ModelRouter, '_retry_stream', stream)
    project = client.post('/projects', headers=auth_headers, json={'name': 'Provider recovery'}).json()
    payload = {'message': 'Which route is stronger?', 'workflow_step': 'client_review', 'provider': 'openai', 'model': 'gpt-4.1', 'attachments': []}
    if path == 'multimodal/stream':
        payload['attachments'] = [{'type': 'image', 'mime_type': 'image/png', 'data': 'AA=='}]
    response = client.post(f"/projects/{project['id']}/chat/{path}", headers=auth_headers, json=payload)
    assert 'event: error' not in response.text and 'event: done' in response.text
    event = ''
    metadata = []
    for line in response.text.splitlines():
        if line.startswith('event: '):
            event = line[7:]
        elif line.startswith('data: ') and event == 'metadata':
            metadata.append(json.loads(line[6:]))
    expected = get_settings().openrouter_vision_model if path == 'multimodal/stream' else mr.PROVIDER_DEFAULT_MODEL['openrouter']
    assert (metadata[-1]['provider'], metadata[-1]['model']) == ('openrouter', expected)
    db_session.expire_all()
    [answer] = db_session.query(ChatMessage).filter_by(project_id=project['id'], role='assistant').all()
    assert answer.content == 'A verified fallback answer / 港畔.'
    assert (answer.provider, answer.model) == ('openrouter', expected)
    [record] = db_session.query(UsageRecord).filter_by(project_id=project['id']).all()
    assert (record.provider, record.model) == ('openrouter', expected)


def test_failed_checkpoint_is_not_a_completed_answer_and_next_attempt_can_succeed(client, auth_headers, db_session, monkeypatch, unavailable_provider):
    project = client.post('/projects', headers=auth_headers, json={'name': 'Retry after outage'}).json()
    pid = project['id']
    payload = {'message': 'Which name is stronger?', 'workflow_step': 'naming', 'provider': 'openrouter', 'model': 'test-model'}
    failed = client.post(f'/projects/{pid}/chat/stream', headers=auth_headers, json=payload)
    assert 'event: error' in failed.text and 'event: done' not in failed.text
    resumed = client.get(f'/projects/{pid}/chat/stream/resume?thread_id=proj-{pid}-default', headers=auth_headers)
    assert 'event: error' in resumed.text and 'event: done' not in resumed.text
    async def stream(*args, **kwargs):
        yield 'A recovered answer.'
    monkeypatch.setattr(mr.ModelRouter, '_retry_stream', stream)
    recovered = client.post(f'/projects/{pid}/chat/stream', headers=auth_headers, json=payload)
    assert 'event: error' not in recovered.text and 'event: done' in recovered.text
    [answer] = db_session.query(ChatMessage).filter_by(project_id=pid, role='assistant').all()
    assert answer.content == 'A recovered answer.'


async def test_failed_automatic_revision_preserves_the_original_answer(client, auth_headers, auth_token, db_session, monkeypatch):
    project = client.post('/projects', headers=auth_headers, json={'name': 'Safe automatic revision'}).json()
    pid = project['id']
    original = '# Positioning\n\nThe original complete draft.'
    db_session.add(ChatMessage(project_id=pid, user_id=auth_token[1], role='assistant', workflow_step='positioning', thread_id=0, content=original))
    db_session.commit()
    monkeypatch.setattr(graph_nodes, 'test_session_factory', sessionmaker(bind=db_session.get_bind()))
    events = []
    monkeypatch.setattr(graph_nodes, 'get_stream_writer', lambda: events.append)
    async def failed(*args, **kwargs):
        yield 'An incomplete revision'
        raise mr.PartialStreamError()
    monkeypatch.setattr(mr.ModelRouter, 'stream', failed)
    result = await graph_nodes.regenerate_node({'project_id': pid, 'user_id': auth_token[1], 'agent': 'brand_strategist', 'workflow_step': 'positioning', 'thread_id': 0, 'provider': 'mock', 'model': 'mock-brandstack', 'user_message': 'Draft positioning', 'response': original})
    assert result['response'] == original
    assert any(event.get('type') == 'regenerate_failed' for event in events)
    assert not any(event.get('type') == 'error' for event in events)
    [answer] = db_session.query(ChatMessage).filter_by(project_id=pid, role='assistant').all()
    assert answer.content == original


@pytest.mark.parametrize('mode', ['complete', 'stream', 'multimodal'])
async def test_request_deadline_cancels_the_provider_without_saving_or_billing_late_content(db_session, auth_token, monkeypatch, mode):
    import asyncio
    from types import SimpleNamespace
    from app.core.config import get_settings
    settings = SimpleNamespace(**{**get_settings().model_dump(), 'llm_request_timeout_sec': 0.01})
    monkeypatch.setattr(mr, 'get_settings', lambda: settings)
    router = mr.ModelRouter(db_session, db_session.get(User, auth_token[1]))
    monkeypatch.setattr(router, '_get_all_keys', lambda: {'openrouter': 'test-key'})
    cancelled = []
    async def handler(request):
        try:
            await asyncio.sleep(2)
            return httpx.Response(200, json={'choices': [{'message': {'content': 'Late answer'}}]})
        finally:
            cancelled.append(True)
    async def stalled(*args, **kwargs):
        try:
            await asyncio.sleep(2)
            yield 'Late answer'
        finally:
            cancelled.append(True)
    original_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: original_client(transport=httpx.MockTransport(handler), **kwargs))
    monkeypatch.setattr(router, '_retry_stream', stalled)
    with pytest.raises(mr.ProviderUnavailableError, match='timed out'):
        if mode == 'complete':
            await router.complete('openrouter', 'test-model', [{'role': 'user', 'content': 'A question'}])
        else:
            response = router.stream('openrouter', 'test-model', []) if mode == 'stream' else router.stream_multimodal('openrouter', 'test-model', [], [])
            async for _ in response:
                pass
    assert cancelled == [True]
    assert db_session.query(UsageRecord).count() == 0
