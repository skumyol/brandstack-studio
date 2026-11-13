"""Release verification must reject failed or corrupted provider streams."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def verifier():
    path = Path(__file__).resolve().parents[3] / 'scripts/verify_deployment.py'
    spec = importlib.util.spec_from_file_location('deployment_verification', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def response_for(events):
    body = ''.join(f'event: {event}\ndata: {json.dumps(data)}\n\n' for event, data in events)
    response = SimpleNamespace(status=200, headers={'Content-Type': 'text/event-stream'})
    class Response:
        status = response.status
        headers = response.headers
        def __iter__(self):
            return iter(body.encode().splitlines(keepends=True))
    return Response()


def valid_events():
    return [
        ('metadata', {'provider': 'auto', 'model': 'auto'}),
        ('metadata', {'provider': 'openrouter', 'model': 'deepseek/test-model'}),
        ('chunk', {'text': '安静'}), ('chunk', {'text': '的'}), ('chunk', {'text': '酒店'}),
        ('done', {'full_response': '安静的酒店'}),
    ]


@pytest.mark.parametrize('failure', ['terminal_error', 'invalid_chunks', 'empty_done', 'changed_answer', 'unresolved_auto'])
def test_deployment_stream_gate_rejects_false_success(verifier, failure):
    events = valid_events()
    if failure == 'terminal_error':
        events.insert(-1, ('error', {'error': 'The provider stopped.'}))
    elif failure == 'invalid_chunks':
        events = [(event, {} if event == 'chunk' else data) for event, data in events]
    elif failure == 'empty_done':
        events[-1] = ('done', {})
    elif failure == 'changed_answer':
        events[-1] = ('done', {'full_response': 'A different answer'})
    else:
        events.pop(1)
    client = SimpleNamespace(request=lambda *args, **kwargs: response_for(events))
    assert verifier.check_sse(client, 1) is False


def test_deployment_stream_gate_accepts_intact_bilingual_answer(verifier):
    client = SimpleNamespace(request=lambda *args, **kwargs: response_for(valid_events()))
    assert verifier.check_sse(client, 1) is True
