"""Custom workflows persist their order and retain the studio's step names in AI prompts."""
import pytest


def test_custom_steps_and_order_persist(client, auth_headers):
    project = client.post('/projects', json={'name': 'Custom workflow'}, headers=auth_headers).json()
    path = f"/projects/{project['id']}/workflow"
    payload = {'step_key': 'custom_workshop_12ab', 'label': 'Stakeholder workshop'}
    created = client.post(path, json=payload, headers=auth_headers)
    assert created.status_code == 200
    keys = [step['step_key'] for step in created.json()]
    keys.insert(1, keys.pop())
    saved = client.put(f'{path}/reorder', json={'step_keys': keys}, headers=auth_headers)
    assert saved.status_code == 200
    reloaded = client.get(path, headers=auth_headers).json()
    assert [step['step_key'] for step in reloaded] == keys
    assert [step['order_index'] for step in reloaded] == list(range(len(keys)))
    assert reloaded[1]['label'] == payload['label']
    guidance = client.get(f"/projects/{project['id']}/next-step", params={'step': payload['step_key']}, headers=auth_headers).json()
    assert guidance['label'] == payload['label']


@pytest.mark.parametrize('suffix', ['', '/stream', '/multimodal/stream'])
def test_custom_step_name_reaches_the_ai(client, auth_headers, db_session, monkeypatch, suffix):
    from sqlalchemy.orm import sessionmaker
    from app.services import graph_nodes
    from app.services.model_router import ModelRouter

    project = client.post('/projects', json={'name': 'Workshop sprint'}, headers=auth_headers).json()
    step = {'step_key': 'custom_step_12ab', 'label': 'Stakeholder interviews'}
    client.post(f"/projects/{project['id']}/workflow", json=step, headers=auth_headers).raise_for_status()
    prompts = []

    async def complete(self, provider, model, messages, **kwargs):
        prompts.append(messages[0]['content'])
        return 'Start with the project stakeholders.'

    async def stream(self, provider, model, messages, *args, **kwargs):
        prompts.append(messages[0]['content'])
        yield 'Start with the project stakeholders.'

    monkeypatch.setattr(ModelRouter, 'complete', complete)
    monkeypatch.setattr(ModelRouter, 'stream', stream)
    monkeypatch.setattr(ModelRouter, 'stream_multimodal', stream)
    monkeypatch.setattr(graph_nodes, 'test_session_factory', sessionmaker(bind=db_session.get_bind()))
    response = client.post(f"/projects/{project['id']}/chat{suffix}", headers=auth_headers, json={
        'message': 'Where should we begin?', 'workflow_step': step['step_key'], 'provider': 'mock', 'model': 'mock-brandstack',
    })
    assert response.status_code == 200
    assert prompts
    assert f"Current workflow step: {step['label']} ({step['step_key']})" in prompts[0]
