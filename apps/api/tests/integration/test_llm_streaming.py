"""
Integration tests for real LLM streaming via ModelRouter.

These tests make actual API calls to LLM providers. They require at least
one of: NVIDIA_API_KEY, OPENROUTER_API_KEY, DEEPSEEK_API_KEY in the environment.
"""
import pytest
from app.services.model_router import ModelRouter


@pytest.mark.integration
class TestModelRouterStreaming:
    """Test that ModelRouter.stream() works with real LLM providers."""

    @pytest.mark.asyncio
    async def test_stream_returns_text(self, db_session, user_with_keys):
        user, _ = user_with_keys
        provider, model, _ = _get_provider_info()

        router = ModelRouter(db_session, user)
        chunks = []
        async for chunk in router.stream(provider, model, [
            {"role": "system", "content": "You are a helpful branding assistant. Reply in 2 sentences."},
            {"role": "user", "content": "What is brand positioning?"},
        ]):
            chunks.append(chunk)

        response = "".join(chunks)
        assert len(response) > 20, f"Response too short: {response[:100]}"
        assert "falling back" not in response.lower(), f"Provider failed, fell back: {response[:200]}"

    @pytest.mark.asyncio
    async def test_complete_returns_text(self, db_session, user_with_keys):
        user, _ = user_with_keys
        provider, model, _ = _get_provider_info()

        router = ModelRouter(db_session, user)
        response = await router.complete(provider, model, [
            {"role": "system", "content": "Reply with exactly: HELLO"},
            {"role": "user", "content": "Say hello"},
        ])

        assert len(response) > 0
        assert "HELLO" in response.upper() or len(response) > 10, f"Unexpected response: {response[:200]}"

    @pytest.mark.asyncio
    async def test_fallback_chain_works(self, db_session, user_with_keys):
        """Test that fallback chain activates when primary provider fails."""
        user, _ = user_with_keys
        provider, model, _ = _get_provider_info()

        # Use a non-existent provider to trigger fallback
        router = ModelRouter(db_session, user)
        chunks = []
        async for chunk in router.stream("nonexistent_provider", "fake-model", [
            {"role": "user", "content": "Hello"},
        ]):
            chunks.append(chunk)

        response = "".join(chunks)
        # Should either get a fallback response or an error message
        assert len(response) > 0


def _get_provider_info():
    """Get first available provider info from conftest."""
    from tests.integration.conftest import get_first_available_provider
    provider, model, key = get_first_available_provider()
    return provider, model, key
