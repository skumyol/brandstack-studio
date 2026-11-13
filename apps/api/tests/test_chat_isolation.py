"""Project boundaries apply to thread IDs and persisted agent checkpoints."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.models import ChatMessage


@pytest.fixture
def conversations(client, auth_headers, auth_token, db_session):
    projects = [client.post('/projects', headers=auth_headers, json={'name': name}).json()['id'] for name in ('Public work', 'Private work')]
    thread = client.post(f'/projects/{projects[1]}/chat/threads', headers=auth_headers, json={'workflow_step': 'naming'}).json()['id']
    db_session.add(ChatMessage(project_id=projects[1], thread_id=thread, user_id=auth_token[1], role='assistant', content='PRIVATE THREAD SENTINEL'))
    db_session.commit()
    return projects, thread


def test_clearing_foreign_thread_never_deletes_its_messages(client, auth_headers, conversations, db_session):
    projects, thread = conversations
    response = client.delete(f'/projects/{projects[0]}/chat/threads/{thread}/messages', headers=auth_headers)
    assert response.status_code == 404
    assert db_session.query(ChatMessage).filter_by(thread_id=thread).count() == 1


@pytest.mark.parametrize('path', ['', '/stream', '/brainstorm/stream', '/multimodal/stream'])
def test_generation_rejects_a_thread_from_another_project(client, auth_headers, conversations, path, monkeypatch):
    from app.routers import chat_stream
    projects, thread = conversations
    graph = Mock(side_effect=AssertionError('A foreign thread must not run an agent'))
    for name in ('get_workflow_graph', 'get_brainstorm_graph', 'get_multimodal_graph'):
        monkeypatch.setattr(chat_stream, name, graph)
    response = client.post(f'/projects/{projects[0]}/chat{path}', headers=auth_headers, json={
        'message': 'Thanks', 'provider': 'mock', 'model': 'mock-brandstack', 'workflow_step': 'naming', 'thread_id': thread,
    })
    assert response.status_code == 404
    graph.assert_not_called()


@pytest.mark.parametrize('foreign_scope', ['project', 'user'])
def test_resume_never_reveals_a_checkpoint_from_another_project(client, auth_headers, auth_token, conversations, monkeypatch, foreign_scope):
    from app.routers import chat_stream
    projects, _ = conversations
    snapshot = SimpleNamespace(values={
        'project_id': projects[1] if foreign_scope == 'project' else projects[0],
        'user_id': auth_token[1] if foreign_scope == 'project' else auth_token[1] + 1,
        'response': 'PRIVATE CHECKPOINT SENTINEL',
    }, next=())
    graph = SimpleNamespace(get_state=Mock(return_value=snapshot), aget_state=AsyncMock(return_value=snapshot))
    monkeypatch.setattr(chat_stream, 'get_workflow_graph', lambda: graph)
    response = client.get(f'/projects/{projects[0]}/chat/stream/resume?thread_id=guessed-key', headers=auth_headers)
    assert 'PRIVATE CHECKPOINT SENTINEL' not in response.text
    assert 'event: error' in response.text or response.status_code == 404


def test_resume_reads_async_checkpoints(client, auth_headers, auth_token, conversations, monkeypatch):
    from app.routers import chat_stream
    projects, _ = conversations
    snapshot = SimpleNamespace(values={'project_id': projects[0], 'user_id': auth_token[1], 'response': 'Restored response'}, next=())
    graph = SimpleNamespace(get_state=Mock(side_effect=AssertionError('Production checkpointer is async')), aget_state=AsyncMock(return_value=snapshot))
    monkeypatch.setattr(chat_stream, 'get_workflow_graph', lambda: graph)
    response = client.get(f'/projects/{projects[0]}/chat/stream/resume?thread_id=own-key', headers=auth_headers)
    assert 'Restored response' in response.text
    graph.aget_state.assert_awaited_once()


async def test_resume_restores_a_real_sqlite_checkpoint(client, auth_headers, auth_token, conversations, monkeypatch, tmp_path):
    import httpx
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
    from app.main import app
    from app.services import workflow_graph

    projects, _ = conversations
    config = {'configurable': {'thread_id': f'proj-{projects[0]}-default'}}
    async with AsyncSqliteSaver.from_conn_string(str(tmp_path / 'checkpoints.sqlite')) as saver:
        await saver.setup()
        monkeypatch.setattr(workflow_graph, '_checkpointer', saver)
        graph = workflow_graph.get_workflow_graph()
        await graph.aupdate_state(config, {
            'project_id': projects[0], 'user_id': auth_token[1],
            'workflow_step': 'client_review', 'response': 'Restored bilingual 回應',
        }, as_node='chat')
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://testserver') as session:
            response = await session.get(f'/projects/{projects[0]}/chat/stream/resume', params={'thread_id': config['configurable']['thread_id']}, headers=auth_headers)
        assert response.status_code == 200
        assert 'event: done' in response.text
        import json
        done = json.loads(next(line[6:] for line in response.text.splitlines() if line.startswith('data: ')))
        assert done['full_response'] == 'Restored bilingual 回應'


@pytest.mark.parametrize('message,model,expected', [
    ('Which names have pronunciation risks?', 'auto', 'deepseek/deepseek-v4-pro-0813'),
    ('Thanks!', 'auto', 'deepseek/deepseek-v4.1-flash'),
    ('Which names have pronunciation risks?', 'pinned-model', 'pinned-model'),
])
def test_nonstreaming_chat_resolves_auto_and_respects_pinned_models(client, auth_headers, auth_token, conversations, db_session, monkeypatch, message, model, expected):
    from app.services.model_router import ModelRouter
    projects, _ = conversations
    db_session.add(ChatMessage(project_id=projects[0], user_id=auth_token[1], role='assistant', content='Harbour House and Quay House are options.', workflow_step='naming', thread_id=0))
    db_session.commit()
    monkeypatch.setattr(ModelRouter, '_get_all_keys', lambda self: {'openrouter': 'test-only-key'})
    completion = AsyncMock(return_value='A considered response')
    monkeypatch.setattr(ModelRouter, 'complete', completion)
    response = client.post(f'/projects/{projects[0]}/chat', headers=auth_headers, json={
        'message': message, 'provider': 'openrouter', 'model': model, 'workflow_step': 'naming',
    })
    assert response.status_code == 200
    assert completion.call_args.args[:2] == ('openrouter', expected)
    assert response.json()['model'] == expected
