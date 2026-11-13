"""Image capabilities must survive provider fallback on every router entry point."""
import httpx
import pytest

from app.models import User, UsageRecord
from app.services.model_router import ModelRouter, ProviderError
from app.core.config import get_settings


@pytest.fixture
def image_router(db_session, auth_token, monkeypatch):
    router = ModelRouter(db_session, db_session.get(User, auth_token[1]))
    monkeypatch.setattr(router, '_get_all_keys', lambda: {'openai': 'test', 'openrouter': 'test', 'deepseek': 'test', 'nvidia': 'test'})
    return router


def image_messages():
    return [{'role': 'user', 'content': [
        {'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,AA=='}},
        {'type': 'text', 'text': 'Describe the lobby palette in English and Chinese.'},
    ]}]


async def test_complete_falls_back_to_qwen_for_images(image_router, monkeypatch, db_session):
    calls = []
    async def handler(request):
        import json
        body = json.loads(request.content)
        calls.append((request.url.host, body))
        if request.url.host == 'api.openai.com':
            return httpx.Response(503, json={'error': 'Simulated unavailable provider'})
        return httpx.Response(200, json={'choices': [{'message': {'content': 'Warm brass / 暖銅色'}}]})
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs))
    response = await image_router.complete('openai', 'gpt-4.1', image_messages())
    assert response == 'Warm brass / 暖銅色'
    assert calls[1][0] == 'openrouter.ai'
    assert calls[1][1]['model'] == get_settings().openrouter_vision_model
    assert calls[1][1]['messages'] == image_messages()
    [record] = db_session.query(UsageRecord).all()
    assert (record.provider, record.model) == ('openrouter', get_settings().openrouter_vision_model)


async def test_stream_falls_back_to_qwen_for_inline_images(image_router, monkeypatch):
    calls = []
    async def stream(url, key, model, messages, **kwargs):
        calls.append((url, model, messages))
        if 'openai.com' in url:
            raise ProviderError('Simulated unavailable provider')
        yield 'Warm brass / 暖銅色'
    monkeypatch.setattr(image_router, '_retry_stream', stream)
    result = ''.join([chunk async for chunk in image_router.stream('openai', 'gpt-4.1', image_messages())])
    assert 'Warm brass / 暖銅色' in result
    assert calls[1][1] == get_settings().openrouter_vision_model


async def test_complete_skips_text_only_deepseek_when_qwen_is_unavailable(image_router, monkeypatch):
    calls = []
    async def handler(request):
        import json
        body = json.loads(request.content)
        calls.append((request.url.host, body['model']))
        if request.url.host != 'integrate.api.nvidia.com':
            return httpx.Response(503, json={'error': 'Simulated unavailable provider'})
        return httpx.Response(200, json={'choices': [{'message': {'content': 'Warm brass / 暖銅色'}}]})
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs))
    await image_router.complete('openai', 'gpt-4.1', image_messages())
    assert [host for host, _ in calls] == ['api.openai.com', 'openrouter.ai', 'integrate.api.nvidia.com']
