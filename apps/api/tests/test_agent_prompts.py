"""Role prompt persistence, isolation, contracts, and execution boundaries."""
import copy
import pytest
from app.models import User
from app.services.agent_prompts import DEFAULT_ROLE_PROMPTS, apply_role_instructions
from app.services.agent_roles import save_role_config


def test_role_instructions_roundtrip_and_reset(client, auth_headers):
    role = next(r for r in client.get('/agent-settings', headers=auth_headers).json()['roles'] if r['role'] == 'memory_curator')
    assert role['default_mode'] == 'shadow'
    assert role['default_prompt'] == DEFAULT_ROLE_PROMPTS['memory_curator']
    payload = {**{k: role[k] for k in ('provider', 'model', 'enabled', 'mode')},
               'options': {'prompt_instructions': '  Keep dates in ISO format.  ', 'existing_option': 7}}
    saved = client.put('/agent-settings/memory_curator', headers=auth_headers, json=payload)
    assert saved.status_code == 200
    assert saved.json()['options'] == {'prompt_instructions': 'Keep dates in ISO format.', 'existing_option': 7}
    loaded = next(r for r in client.get('/agent-settings', headers=auth_headers).json()['roles'] if r['role'] == 'memory_curator')
    assert loaded == saved.json()
    assert client.delete('/agent-settings/memory_curator', headers=auth_headers).status_code == 200
    reset = next(r for r in client.get('/agent-settings', headers=auth_headers).json()['roles'] if r['role'] == 'memory_curator')
    assert reset['options'] == {} and reset['mode'] == reset['default_mode']


@pytest.mark.parametrize('role,prompt', [('conversation_agent', 'x' * 6001), ('memory_curator', 123), ('embedding', 'Write poetically')])
def test_invalid_instructions_do_not_change_saved_settings(client, auth_headers, role, prompt):
    response = client.put(f'/agent-settings/{role}', headers=auth_headers, json={'options': {'prompt_instructions': prompt}})
    assert response.status_code == 422
    saved = next(r for r in client.get('/agent-settings', headers=auth_headers).json()['roles'] if r['role'] == role)
    assert saved['options'] == {}


@pytest.mark.parametrize('role', list(DEFAULT_ROLE_PROMPTS))
def test_prompts_preserve_task_contract_history_and_user_isolation(client, auth_headers, db_session, role):
    client.get('/agent-settings', headers=auth_headers)
    user = db_session.query(User).first()
    other = User(email='other@test.dev', name='Other', password_hash='unused')
    db_session.add(other)
    db_session.commit()
    save_role_config(db_session, user, role, provider='mock', model='m', enabled=True, mode='apply',
                     options={'prompt_instructions': 'Prefer Cantonese examples.'})
    original = [{'role': 'system', 'content': 'Return JSON only: {"result": str}.'},
                {'role': 'user', 'content': [{'type': 'text', 'text': 'Current task'}]}]
    snapshot = copy.deepcopy(original)
    result = apply_role_instructions(db_session, user, role, original)
    assert DEFAULT_ROLE_PROMPTS[role] in result[0]['content']
    assert 'Prefer Cantonese examples.' in result[0]['content']
    assert result[0]['content'].endswith(original[0]['content'])
    assert result[1] == original[1] and original == snapshot
    assert 'Prefer Cantonese examples.' not in apply_role_instructions(db_session, other, role, original)[0]['content']
    assert apply_role_instructions(db_session, other, 'embedding', original) == original


async def test_source_vision_receives_saved_prompt_and_keeps_image(client, auth_headers, db_session, monkeypatch):
    from app.services.source_pipeline import _vision
    from app.services.model_router import ModelRouter
    client.get('/agent-settings', headers=auth_headers)
    user = db_session.query(User).first()
    save_role_config(db_session, user, 'source_analyst', provider='mock', model='m', enabled=True, mode='apply',
                     options={'prompt_instructions': 'Describe typography precisely.'})
    captured = []
    async def complete(self, provider, model, messages, **kwargs):
        captured.extend(messages)
        return '{"text": "Sign", "visual": "Serif type"}'
    monkeypatch.setattr(ModelRouter, 'complete', complete)
    assert await _vision(db_session, user, b'image', 'image/png', 1) == {'text': 'Sign', 'visual': 'Serif type'}
    assert 'Describe typography precisely.' in captured[0]['content']
    assert captured[1]['content'][1]['image_url']['url'].startswith('data:image/png;base64,')


async def test_chat_stream_receives_lead_instructions(client, auth_headers, db_session, monkeypatch):
    from app.services import graph_nodes
    from app.services.model_router import ModelRouter
    project = client.post('/projects', headers=auth_headers, json={'name': 'Harbour', 'project_type': 'hotel'}).json()
    user = db_session.query(User).first()
    save_role_config(db_session, user, 'conversation_agent', provider='mock', model='m', enabled=True, mode='apply',
                     options={'prompt_instructions': 'Give one explicit trade-off.'})
    captured = []
    async def stream(self, provider, model, messages, **kwargs):
        captured.extend(messages)
        yield 'A focused recommendation.'
    monkeypatch.setattr(ModelRouter, 'stream', stream)
    monkeypatch.setattr(graph_nodes, '_get_session', lambda: db_session)
    monkeypatch.setattr(graph_nodes, 'get_stream_writer', lambda: lambda event: None)
    result = await graph_nodes.chat_node({'project_id': project['id'], 'user_id': user.id, 'agent': 'brand_strategist',
                                         'provider': 'mock', 'model': 'm', 'workflow_step': 'positioning',
                                         'user_message': 'hello', 'context': {}, 'thread_id': None})
    assert result['response'] == 'A focused recommendation.'
    assert 'Give one explicit trade-off.' in captured[0]['content']
    assert 'Positioning Routes' in captured[0]['content']


def test_non_streaming_chat_receives_saved_instructions(client, auth_headers, db_session, monkeypatch):
    from app.services.model_router import ModelRouter
    project = client.post('/projects', headers=auth_headers, json={'name': 'Harbour'}).json()
    user = db_session.query(User).first()
    save_role_config(db_session, user, 'conversation_agent', provider='mock', model='m', enabled=True, mode='apply',
                     options={'prompt_instructions': 'Explain commercial trade-offs.'})
    captured = []
    async def complete(self, provider, model, messages, **kwargs):
        captured.extend(messages)
        return 'A specific answer.'
    monkeypatch.setattr(ModelRouter, 'complete', complete)
    response = client.post(f"/projects/{project['id']}/chat", headers=auth_headers,
                           json={'message': 'Compare the positioning routes.', 'provider': 'mock', 'model': 'm', 'workflow_step': 'positioning'})
    assert response.status_code == 200, response.text
    assert 'Explain commercial trade-offs.' in captured[0]['content']
    assert captured[-1]['content'] == 'Compare the positioning routes.'
