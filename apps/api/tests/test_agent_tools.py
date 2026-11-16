"""Tool assignment, multi-round observations, runtime limits and access control."""
import asyncio
import copy
import json

import pytest

from app.models import OutputDocument, Project, User
from app.services import tools
from app.services.agent_roles import save_role_config
from app.services.delegation import TaskSpec


@pytest.fixture
def setup_project(client, auth_headers, db_session):
    pid = client.post('/projects', headers=auth_headers, json={'name': 'Tools'}).json()['id']
    user = db_session.query(User).first()
    doc = OutputDocument(project_id=pid, title='Audience study', output_type='audience',
                         content_markdown='Local residents visit on weekdays.', status='draft', version=1)
    db_session.add(doc)
    db_session.commit()
    return pid, user, doc


class Planner:
    def __init__(self, *batches):
        self.batches = iter(batches)
        self.inputs = []

    async def complete_with_tools(self, provider, model, messages, definitions, **kwargs):
        self.inputs.append((copy.deepcopy(messages), copy.deepcopy(definitions)))
        return {'tool_calls': next(self.batches, []), 'finish_reason': 'stop'}


def call(name, **args):
    return {'name': name, 'arguments': args}


async def gather(db, setup, planner, messages=None, **kwargs):
    pid, user, _ = setup
    return await tools.gather_tool_evidence(
        messages or [{'role': 'system', 'content': 'Return the requested format.'},
                     {'role': 'user', 'content': '再解釋這個方向'}],
        db=db, user=user, project_id=pid, router=planner, provider='openrouter', model='test', **kwargs)


async def test_dependent_project_search_then_read_without_keyword_gate(db_session, setup_project, monkeypatch):
    pid, user, doc = setup_project
    async def search(*args, **kwargs):
        assert args[2] == pid
        return [{'collection': 'artifact', 'ref_type': 'output', 'ref_id': doc.id, 'page': 12,
                 'authority': 'source_supported', 'locator': {'title': doc.title}, 'content': 'Weekday visits'}]
    monkeypatch.setattr('app.services.retrieval.hybrid_search', search)
    planner = Planner([call('search_project', query='audience visits')],
                      [call('file_read', document_id=doc.id)], [])
    original = [{'role': 'system', 'content': 'Return JSON.'}, {'role': 'user', 'content': '再解釋這個方向'}]
    snapshot = copy.deepcopy(original)
    final, results, rounds = await gather(db_session, setup_project, planner, original)
    assert [r['tool'] for r in results] == ['search_project', 'file_read'] and rounds == 3
    observed = planner.inputs[1][0][-1]['content']
    assert 'ref_id' in observed and '12' in observed and 'source_supported' in observed
    assert 'Local residents visit on weekdays.' in final[-1]['content']
    assert original == snapshot and all(m['role'] != 'tool' for m in final)
    assert 'Tool planning phase only' in planner.inputs[0][0][0]['content']
    assert 'Tool planning phase only' not in final[0]['content']


async def test_ready_skips_tools_and_keeps_final_prompt(db_session, setup_project):
    planner = Planner([])
    final, results, rounds = await gather(db_session, setup_project, planner)
    assert results == [] and rounds == 1
    assert final[-1]['content'] == '再解釋這個方向'


async def test_tool_budget_covers_entire_batch(db_session, setup_project):
    planner = Planner([call('file_read', document_id=i) for i in range(1, 10)])
    _, results, rounds = await gather(db_session, setup_project, planner)
    assert len(results) == 3 and rounds == 1


async def test_repeated_call_is_not_executed_twice(db_session, setup_project):
    doc = setup_project[2]
    same = call('file_read', document_id=doc.id)
    planner = Planner([same], [same], [same])
    _, results, rounds = await gather(db_session, setup_project, planner)
    assert len(results) == 1 and rounds == 2


@pytest.mark.parametrize('name,args,role,allowed', [
    ('web_search', {'query': 'market'}, 'strategy_critic', None),
    ('request_research', {'question': 'Investigate the market'}, 'research_analyst', None),
    ('search_project', {'query': 'audience'}, 'memory_curator', None),
    ('file_read', {'document_id': 1}, 'conversation_agent', []),
    ('file_read', {'document_id': 1}, 'unknown', None),
])
async def test_role_and_task_restrictions_before_io(db_session, setup_project, name, args, role, allowed):
    pid, user, _ = setup_project
    result = await tools.execute_tool(name, args, db=db_session, user=user, project_id=pid,
                                      role=role, allowed_tools=allowed)
    assert 'not allowed' in result


@pytest.mark.parametrize('name,args', [
    ('web_search', {'query': ' '}), ('web_search', {'query': 'x', 'max_results': 200}),
    ('file_read', {'document_id': '1'}), ('file_read', {'document_id': 1, 'project_id': 999}),
    ('request_research', {'question': 'short'}), ('search_project', ['bad']),
    ('search_project', {'query': 'x', 'collections': ['secrets']}),
])
async def test_bad_arguments_do_not_execute(db_session, setup_project, name, args):
    pid, user, _ = setup_project
    result = await tools.execute_tool(name, args, db=db_session, user=user, project_id=pid)
    assert result.startswith('Error: invalid')


async def test_project_access_is_checked_at_tool_boundary(db_session, setup_project):
    pid, _, doc = setup_project
    other = User(email='unrelated@test.dev', name='Other', password_hash='unused')
    db_session.add(other)
    db_session.commit()
    result = await tools.execute_tool('file_read', {'document_id': doc.id}, db=db_session, user=other, project_id=pid)
    assert 'Local residents' not in result and 'not found' in result


async def test_critic_offered_only_project_reads(db_session, setup_project):
    planner = Planner([call('web_search', query='unnecessary research')], [])
    _, results, _ = await gather(db_session, setup_project, planner, role='strategy_critic')
    assert {t['function']['name'] for t in planner.inputs[0][1]} == {'file_read', 'search_project'}
    assert 'not allowed' in results[0]['result']


async def test_disabled_role_and_empty_task_tools_skip_planning(db_session, setup_project):
    _, user, _ = setup_project
    planner = Planner([])
    await gather(db_session, setup_project, planner, allowed_tools=[])
    save_role_config(db_session, user, 'conversation_agent', provider='mock', model='m', enabled=False, mode='off')
    await gather(db_session, setup_project, planner)
    assert planner.inputs == []


async def test_timeout_preserves_evidence_and_allows_final_generation(db_session, setup_project, monkeypatch):
    class Hung(Planner):
        async def complete_with_tools(self, *args, **kwargs):
            if self.inputs:
                await asyncio.sleep(1)
            return await super().complete_with_tools(*args, **kwargs)
    monkeypatch.setattr(tools, 'TOOL_ROUND_TIMEOUT', 0.02)
    planner = Hung([call('file_read', document_id=setup_project[2].id)])
    final, results, _ = await gather(db_session, setup_project, planner)
    assert 'Local residents' in final[-1]['content']
    assert 'budget exhausted' in results[-1]['result']


async def test_planning_failure_is_reported_as_evidence_gap(db_session, setup_project):
    class Failed(Planner):
        async def complete_with_tools(self, *args, **kwargs):
            return {'finish_reason': 'error', 'content': 'private provider details'}
    final, results, _ = await gather(db_session, setup_project, Failed())
    assert 'not completed' in final[-1]['content']
    assert 'private provider details' not in json.dumps(results)


async def test_research_delegation_stops_and_retains_approval(db_session, setup_project):
    from app.models import Job
    planner = Planner([call('request_research', question='Investigate weekday visitors')],
                      [call('web_search', query='should not run')])
    _, results, rounds = await gather(db_session, setup_project, planner)
    assert rounds == 1 and len(results) == 1
    assert db_session.query(Job).filter(Job.kind == 'research.run').one().status == 'awaiting_approval'


def test_task_tool_defaults_and_invalid_assignments():
    assert TaskSpec(kind='research', objective='A valid objective').allowed_tools == ['web_search']
    assert TaskSpec(kind='critique', objective='A valid objective').allowed_tools == ['search_project', 'file_read']
    assert TaskSpec(kind='research', objective='A valid objective', allowed_tools=[]).allowed_tools == []
    with pytest.raises(ValueError):
        TaskSpec(kind='research', objective='A valid objective', allowed_tools=['file_read'])


async def test_streaming_chat_uses_tools_then_streams_final(db_session, setup_project, monkeypatch):
    from app.services import graph_nodes
    from app.services.model_router import ModelRouter
    pid, user, doc = setup_project
    plans, streamed, events = [], [], []
    async def plan(self, provider, model, messages, definitions, **kwargs):
        plans.append(messages)
        return {'tool_calls': [call('file_read', document_id=doc.id)] if len(plans) == 1 else []}
    async def stream(self, provider, model, messages, **kwargs):
        streamed.extend(messages)
        yield 'A grounded '
        yield 'recommendation.'
    monkeypatch.setattr(ModelRouter, 'complete_with_tools', plan)
    monkeypatch.setattr(ModelRouter, 'stream', stream)
    monkeypatch.setattr(ModelRouter, '_get_all_keys', lambda self: {'openrouter': 'fake-test-key'})
    monkeypatch.setattr(graph_nodes, '_get_session', lambda: db_session)
    monkeypatch.setattr(graph_nodes, 'get_stream_writer', lambda: events.append)
    result = await graph_nodes.chat_node({'project_id': pid, 'user_id': user.id, 'agent': 'brand_strategist',
                                         'provider': 'openrouter', 'model': 'test', 'workflow_step': 'positioning',
                                         'user_message': 'Make this sharper', 'context': {}, 'thread_id': None})
    assert result['response'] == 'A grounded recommendation.' and result['tool_iterations'] == 2
    assert 'Local residents visit on weekdays.' in streamed[-1]['content']
    assert [e['text'] for e in events if e['type'] == 'chunk'] == ['A grounded ', 'recommendation.']
    assert 'Tool planning phase only' not in streamed[0]['content']


def test_non_streaming_chat_also_uses_role_tools(client, auth_headers, db_session, setup_project, monkeypatch):
    from app.services.model_router import ModelRouter
    pid, _, doc = setup_project
    captured, plans = [], []
    async def plan(self, provider, model, messages, definitions, **kwargs):
        plans.append(messages)
        return {'tool_calls': [call('file_read', document_id=doc.id)] if len(plans) == 1 else []}
    async def complete(self, provider, model, messages, **kwargs):
        captured.extend(messages)
        return 'Grounded recommendation.'
    monkeypatch.setattr(ModelRouter, 'complete_with_tools', plan)
    monkeypatch.setattr(ModelRouter, 'complete', complete)
    monkeypatch.setattr(ModelRouter, '_get_all_keys', lambda self: {'openrouter': 'fake-test-key'})
    response = client.post(f'/projects/{pid}/chat', headers=auth_headers,
                           json={'message': '再解釋這個方向', 'provider': 'openrouter', 'model': 'test'})
    assert response.status_code == 200, response.text
    assert 'Local residents visit on weekdays.' in captured[-1]['content']


async def test_vision_uses_source_role_model_and_custom_instructions(db_session, setup_project, monkeypatch):
    from app.services.model_router import ModelRouter
    pid, user, _ = setup_project
    save_role_config(db_session, user, 'source_analyst', provider='mock', model='source-test', enabled=True,
                     mode='apply', options={'prompt_instructions': 'Describe the typography precisely.'})
    captured = []
    async def complete(self, provider, model, messages, **kwargs):
        captured.append((provider, model, messages))
        return 'Visible serif lettering.'
    monkeypatch.setattr(ModelRouter, 'complete', complete)
    router = ModelRouter(db_session, user)
    result = await tools.execute_tool('vision_analyze', {'image_url': 'data:image/png;base64,abc'},
                                      db=db_session, user=user, project_id=pid, model_router=router,
                                      provider='openrouter', model='lead-model')
    assert 'serif' in result
    provider, model, messages = captured[0]
    assert (provider, model) == ('mock', 'source-test')
    assert 'Describe the typography precisely.' in messages[0]['content']
    assert messages[1]['content'][1]['image_url']['url'] == 'data:image/png;base64,abc'


async def test_critic_worker_uses_only_allowed_project_tools(db_session, setup_project, monkeypatch):
    from app.services import artifacts, critic
    from app.services.model_router import ModelRouter
    pid, user, doc = setup_project
    project = db_session.get(Project, pid)
    art = artifacts.create_artifact(db_session, project, kind='positioning', title='Route A', sections=[{'id': 's1', 'title': 'Audience', 'body': 'Local residents.'}], actor='lead_strategist')
    plans, captured = [], []
    async def plan(self, provider, model, messages, definitions, **kwargs):
        plans.append(definitions)
        return {'tool_calls': [call('file_read', document_id=doc.id)] if len(plans) == 1 else []}
    async def complete(self, provider, model, messages, **kwargs):
        captured.extend(messages)
        return '{"issues": [], "missing_evidence": []}'
    monkeypatch.setattr(ModelRouter, 'complete_with_tools', plan)
    monkeypatch.setattr(ModelRouter, 'complete', complete)
    monkeypatch.setattr(ModelRouter, '_get_all_keys', lambda self: {'openrouter': 'fake-test-key'})
    await critic.run_critique(db_session, user, project, art, allowed_tools=['file_read'])
    assert {t['function']['name'] for t in plans[0]} == {'file_read'}
    assert 'Local residents visit on weekdays.' in captured[-1]['content']


def test_evidence_does_not_replay_image_blobs_and_marks_truncation():
    messages = [{'role': 'user', 'content': 'Describe the image'}]
    observation = {'tool': 'vision_analyze', 'args': {'image_url': 'data:image/png;base64,private-image-data'},
                   'result': 'Serif lettering. ' * 100}
    final = tools.with_tool_results(messages, [observation], max_chars=80)
    assert 'private-image-data' not in final[-1]['content']
    assert '[image data omitted]' in final[-1]['content'] and '[truncated excerpt]' in final[-1]['content']
    assert observation['args']['image_url'].endswith('private-image-data')


def test_settings_expose_application_owned_tool_assignments(client, auth_headers):
    from app.services.agent_tool_policy import ROLE_TOOLS
    roles = client.get('/agent-settings', headers=auth_headers).json()['roles']
    assert {r['role']: r['tools'] for r in roles} == {role: list(names) for role, names in ROLE_TOOLS.items()}
