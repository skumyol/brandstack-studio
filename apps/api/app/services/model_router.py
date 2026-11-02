import asyncio
import json
import os
import logging
import httpx
from typing import AsyncGenerator
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.security import decrypt_secret
from app.models import ProviderKey, User

log = logging.getLogger("brandstack")

MAX_RETRIES = 5
MAX_429_RETRIES = 2
INITIAL_BACKOFF = 1.0

# Provider URL mapping for OpenAI-compatible providers
PROVIDER_URLS = {
    "openai": "https://api.openai.com/v1/chat/completions",
    "deepseek": "https://api.deepseek.com/chat/completions",
    "qwen": "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
    "nvidia": "https://integrate.api.nvidia.com/v1/chat/completions",
}

# Fallback chain: if primary provider fails, try these in order
FALLBACK_CHAIN = ["nvidia", "openrouter", "deepseek"]

# Default model for each provider (used when falling back)
PROVIDER_DEFAULT_MODEL = {
    "nvidia": "mistralai/mistral-medium-3.5-128b",
    "openrouter": "deepseek/deepseek-v4-pro-0813",
    "deepseek": "deepseek-chat",
}


class RateLimitError(Exception):
    """Raised when the API returns a 429 rate limit error."""
    def __init__(self, message: str, retry_after: float = 5.0):
        self.message = message
        self.retry_after = retry_after
        super().__init__(message)


class ProviderError(Exception):
    """Raised when a provider fails permanently (all retries exhausted)."""
    pass


class ModelRouter:
    def __init__(self, db: Session, user: User):
        self.db = db
        self.user = user
        # Provider/model that actually served the most recent call. Differs from
        # the requested pair after a fallback, and is what usage is billed to.
        self.last_provider: str | None = None
        self.last_model: str | None = None

    def _served_by(self, provider: str, model: str) -> None:
        self.last_provider = provider
        self.last_model = model

    def _bill(self, messages: list[dict], response_text: str, usage: dict | None) -> None:
        """Record usage for a completed non-streaming call; never raises."""
        if not response_text or self.last_provider is None:
            return
        ctx = usage or {}
        try:
            self.record_llm_usage(
                self.last_provider, self.last_model or "", messages, response_text,
                project_id=ctx.get("project_id"),
                agent=ctx.get("agent", ""),
                workflow_step=ctx.get("workflow_step", ""),
            )
        except Exception as e:
            log.warning(f"Usage recording failed: {e}")
            self.db.rollback()

    def _get_key(self, provider: str) -> str | None:
        row = self.db.query(ProviderKey).filter(
            ProviderKey.user_id == self.user.id,
            ProviderKey.provider == provider
        ).first()
        return decrypt_secret(row.encrypted_api_key) if row else None

    def _get_all_keys(self) -> dict[str, str]:
        """Get all available provider keys for the user."""
        rows = self.db.query(ProviderKey).filter(
            ProviderKey.user_id == self.user.id
        ).all()
        return {row.provider: decrypt_secret(row.encrypted_api_key) for row in rows}

    async def complete(self, provider: str, model: str, messages: list[dict], *, temperature: float = 0.4, response_format: dict | None = None, usage: dict | None = None) -> str:
        """Non-streaming completion. Uses a single HTTP request (stream=False) for speed.

        Successful real-provider calls are billed to the provider that actually
        answered. `usage` may carry project_id / agent / workflow_step context.
        """
        if provider == "mock":
            self._served_by("mock", model)
            content = "".join([c async for c in self._mock_stream(messages)])
            self._bill(messages, content, usage)
            return content

        all_keys = self._get_all_keys()
        providers_to_try = [provider]
        for fb in FALLBACK_CHAIN:
            if fb != provider and fb in all_keys:
                providers_to_try.append(fb)

        last_error_msg = None
        for prov_idx, prov in enumerate(providers_to_try):
            api_key = all_keys.get(prov)
            if not api_key:
                continue
            prov_model = model if prov == provider else PROVIDER_DEFAULT_MODEL.get(prov, model)
            log.info(f"Trying provider {prov}/{prov_model} (attempt {prov_idx + 1}/{len(providers_to_try)})")

            if prov == "anthropic":
                # Anthropic needs special handling — fall back to streaming
                chunks = []
                try:
                    async for chunk in self._retry_anthropic_stream(api_key, prov_model, messages, temperature=temperature, response_format=response_format):
                        chunks.append(chunk)
                    content = "".join(chunks)
                    self._served_by(prov, prov_model)
                    self._bill(messages, content, usage)
                    return content
                except ProviderError as e:
                    last_error_msg = str(e)
                    log.warning(f"Provider {prov} failed: {e}")
                    continue

            url = PROVIDER_URLS.get(prov)
            if not url:
                continue

            headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
            if "openrouter.ai" in url:
                settings = get_settings()
                headers["HTTP-Referer"] = settings.openrouter_referer
                headers["X-Title"] = "BrandStack Studio"

            body: dict = {"model": prov_model, "messages": messages, "temperature": temperature, "stream": False}
            if response_format:
                body["response_format"] = response_format

            try:
                async with httpx.AsyncClient(timeout=httpx.Timeout(connect=10, read=300, write=30, pool=10)) as client:
                    resp = await client.post(url, headers=headers, json=body)
                    if resp.status_code == 429:
                        retry_after = float(resp.headers.get("Retry-After", "5"))
                        raise RateLimitError(resp.text[:300], retry_after)
                    if resp.status_code >= 400:
                        last_error_msg = f"API error {resp.status_code}: {resp.text[:300]}"
                        log.warning(f"Provider {prov} failed: {last_error_msg}")
                        continue
                    data = resp.json()
                    choices = data.get("choices", [])
                    if not choices:
                        last_error_msg = "No choices in response"
                        continue
                    content = choices[0].get("message", {}).get("content", "") or ""
                    if content:
                        self._served_by(prov, prov_model)
                        self._bill(messages, content, usage)
                        return content
                    last_error_msg = "Empty content in response"
            except RateLimitError as e:
                last_error_msg = str(e)
                log.warning(f"Provider {prov} rate limited: {e}")
                continue
            except (httpx.ConnectError, httpx.ReadTimeout, httpx.RemoteProtocolError) as e:
                last_error_msg = str(e)
                log.warning(f"Provider {prov} connection error: {e}")
                continue

        if last_error_msg:
            return f"All providers failed. Last error: {last_error_msg}"
        return "No available providers with API keys. Add a key in Settings or use mock mode."

    async def complete_with_tools(
        self,
        provider: str,
        model: str,
        messages: list[dict],
        tools: list[dict],
        *,
        temperature: float = 0.4,
        usage: dict | None = None,
    ) -> dict:
        """Non-streaming completion with tool calling support.

        Returns dict with:
        - "content": str — text response (may be empty if only tool calls)
        - "tool_calls": list[dict] — tool calls from the model, each with name + arguments
        - "finish_reason": str — "stop", "tool_calls", or "length"
        """
        if provider == "mock":
            return {"content": "Mock response — tools not available in mock mode.", "tool_calls": [], "finish_reason": "stop"}

        all_keys = self._get_all_keys()
        api_key = all_keys.get(provider)
        if not api_key:
            return {"content": f"No API key for provider '{provider}'.", "tool_calls": [], "finish_reason": "stop"}

        url = PROVIDER_URLS.get(provider)
        if not url:
            return {"content": f"Provider '{provider}' not supported for tool calling.", "tool_calls": [], "finish_reason": "stop"}

        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        if "openrouter.ai" in url:
            settings = get_settings()
            headers["HTTP-Referer"] = settings.openrouter_referer
            headers["X-Title"] = "BrandStack Studio"

        body: dict = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "stream": False,
            "tools": tools,
            "tool_choice": "auto",
        }

        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(connect=10, read=120, write=30, pool=10)) as client:
                resp = await client.post(url, headers=headers, json=body)
                if resp.status_code >= 400:
                    return {"content": f"API error {resp.status_code}: {resp.text[:300]}", "tool_calls": [], "finish_reason": "error"}

                data = resp.json()
                choice = data.get("choices", [{}])[0]
                message = choice.get("message", {})
                content = message.get("content", "") or ""
                raw_tool_calls = message.get("tool_calls", []) or []
                finish_reason = choice.get("finish_reason", "stop")

                parsed_tool_calls = []
                for tc in raw_tool_calls:
                    fn = tc.get("function", {})
                    try:
                        args = json.loads(fn.get("arguments", "{}"))
                    except json.JSONDecodeError:
                        args = {}
                    parsed_tool_calls.append({
                        "id": tc.get("id", ""),
                        "name": fn.get("name", ""),
                        "arguments": args,
                    })

                self._served_by(provider, model)
                billed_output = content + "".join(json.dumps(tc["arguments"]) for tc in parsed_tool_calls)
                self._bill(messages, billed_output, usage)
                return {"content": content, "tool_calls": parsed_tool_calls, "finish_reason": finish_reason}

        except Exception as e:
            log.error(f"Tool calling request failed: {e}")
            return {"content": f"Tool calling failed: {e}", "tool_calls": [], "finish_reason": "error"}

    def record_llm_usage(
        self,
        provider: str,
        model: str,
        messages: list[dict],
        response_text: str,
        project_id: int | None = None,
        agent: str = "",
        workflow_step: str = "",
    ) -> None:
        """Record token usage and cost estimate for an LLM call.

        If this router served a call after falling back, the fallback
        provider/model is billed instead of the requested pair.
        """
        from app.services.usage import record_usage, _count_tokens
        if self.last_provider and provider not in ("hermes",):
            provider, model = self.last_provider, self.last_model or model
        input_tokens = sum(_count_tokens(m.get("content", "")) for m in messages)
        output_tokens = _count_tokens(response_text)
        record_usage(
            self.db, self.user.id, project_id,
            provider, model, agent, workflow_step,
            input_tokens, output_tokens,
        )
        self.db.commit()

    async def embed(self, text: str, *, provider: str = "openai", model: str = "text-embedding-3-small") -> list[float]:
        """Generate an embedding for the given text using OpenAI-compatible embeddings API.

        Falls back to None if no suitable provider key is available.
        """
        api_key = self._get_key(provider)
        if not api_key:
            # Try openrouter as fallback
            provider = "openrouter"
            api_key = self._get_key(provider)
            if not api_key:
                return []

        url = PROVIDER_URLS.get(provider, "").replace("/chat/completions", "/embeddings")
        if not url:
            return []

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                url,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "input": text[:8000],  # cap input length
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return data.get("data", [{}])[0].get("embedding", [])

    async def stream_multimodal(self, provider: str, model: str, messages: list[dict], attachments: list[dict], *, temperature: float = 0.4) -> AsyncGenerator[str, None]:
        """Streaming completion with multimodal attachments (images/PDFs as base64).
        Builds OpenAI-compatible content arrays with image_url parts."""
        if provider == "mock":
            self._served_by("mock", model)
            async for chunk in self._mock_stream(messages):
                yield chunk
            return

        all_keys = self._get_all_keys()
        providers_to_try = [provider]
        for fb in FALLBACK_CHAIN:
            if fb != provider and fb in all_keys:
                providers_to_try.append(fb)

        last_error_msg = None
        for prov_idx, prov in enumerate(providers_to_try):
            api_key = all_keys.get(prov)
            if not api_key:
                continue

            prov_model = model if prov == provider else PROVIDER_DEFAULT_MODEL.get(prov, model)
            log.info(f"Trying multimodal provider {prov}/{prov_model} (attempt {prov_idx + 1}/{len(providers_to_try)})")

            self._served_by(prov, prov_model)
            if prov_idx > 0:
                yield f"\n\n--- Falling back to {prov} / {prov_model} ---\n\n"

            # Build multimodal messages: convert last user message to content array
            mm_messages = []
            for msg in messages:
                if msg["role"] == "user" and attachments:
                    content_parts = []
                    # Images/files first, then text (NVIDIA VLM expects this order)
                    for att in attachments:
                        content_parts.append({
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:{att['mime_type']};base64,{att['data']}"
                            }
                        })
                    if msg["content"]:
                        content_parts.append({"type": "text", "text": msg["content"]})
                    mm_messages.append({"role": "user", "content": content_parts})
                else:
                    mm_messages.append(msg)

            try:
                if prov in PROVIDER_URLS:
                    async for chunk in self._retry_stream(PROVIDER_URLS[prov], api_key, prov_model, mm_messages, temperature=temperature):
                        yield chunk
                    return
                elif prov == "anthropic":
                    async for chunk in self._retry_anthropic_stream(api_key, prov_model, mm_messages, temperature=temperature):
                        yield chunk
                    return
                else:
                    continue
            except ProviderError as e:
                last_error_msg = str(e)
                log.warning(f"Multimodal provider {prov} failed: {e}")
                continue

        if last_error_msg:
            yield f"All providers failed. Last error: {last_error_msg}"
        else:
            yield f"No available providers with API keys. Add a key in Settings or use mock mode."

    async def stream(self, provider: str, model: str, messages: list[dict], *, temperature: float = 0.4, response_format: dict | None = None) -> AsyncGenerator[str, None]:
        """Streaming completion with rotating retry across providers."""
        if provider == "mock":
            self._served_by("mock", model)
            async for chunk in self._mock_stream(messages):
                yield chunk
            return

        all_keys = self._get_all_keys()

        # Build the list of providers to try: primary first, then fallbacks
        providers_to_try = [provider]
        for fb in FALLBACK_CHAIN:
            if fb != provider and fb in all_keys:
                providers_to_try.append(fb)

        last_error_msg = None
        for prov_idx, prov in enumerate(providers_to_try):
            api_key = all_keys.get(prov)
            if not api_key:
                continue

            prov_model = model if prov == provider else PROVIDER_DEFAULT_MODEL.get(prov, model)
            log.info(f"Trying provider {prov}/{prov_model} (attempt {prov_idx + 1}/{len(providers_to_try)})")

            self._served_by(prov, prov_model)
            if prov_idx > 0:
                yield f"\n\n--- Falling back to {prov} / {prov_model} ---\n\n"

            try:
                if prov == "anthropic":
                    async for chunk in self._retry_anthropic_stream(api_key, prov_model, messages, temperature=temperature, response_format=response_format):
                        yield chunk
                    return
                elif prov in PROVIDER_URLS:
                    async for chunk in self._retry_stream(PROVIDER_URLS[prov], api_key, prov_model, messages, temperature=temperature, response_format=response_format):
                        yield chunk
                    return
                else:
                    continue
            except ProviderError as e:
                last_error_msg = str(e)
                log.warning(f"Provider {prov} failed: {e}")
                continue

        if last_error_msg:
            yield f"All providers failed. Last error: {last_error_msg}"
        else:
            yield f"No available providers with API keys. Add a key in Settings or use mock mode."

    async def _retry_stream(self, url: str, api_key: str, model: str, messages: list[dict], *, temperature: float = 0.4, response_format: dict | None = None) -> AsyncGenerator[str, None]:
        """OpenAI-compatible stream with retry on connection errors and 429 rate limits.
        Raises ProviderError if all retries exhausted (for rotating retry)."""
        last_error = None
        rate_limit_count = 0
        for attempt in range(MAX_RETRIES):
            try:
                async for chunk in self._openai_compatible_stream(url, api_key, model, messages, temperature=temperature, response_format=response_format):
                    yield chunk
                return
            except (httpx.ConnectError, httpx.ReadTimeout, httpx.RemoteProtocolError) as e:
                last_error = e
                if attempt < MAX_RETRIES - 1:
                    await asyncio.sleep(INITIAL_BACKOFF * (2 ** attempt))
                    continue
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 429:
                    rate_limit_count += 1
                    if rate_limit_count <= MAX_429_RETRIES:
                        retry_after = e.response.headers.get("Retry-After", "5")
                        try:
                            wait = min(float(retry_after), 5.0)
                        except ValueError:
                            wait = INITIAL_BACKOFF * (2 ** attempt)
                        last_error = e
                        await asyncio.sleep(wait)
                        continue
                    raise ProviderError(f"Rate limited (429) after {rate_limit_count} retries: {e.response.text[:200]}")
                if e.response.status_code >= 500 and attempt < MAX_RETRIES - 1:
                    last_error = e
                    await asyncio.sleep(INITIAL_BACKOFF * (2 ** attempt))
                    continue
                raise ProviderError(f"API error {e.response.status_code}: {e.response.text[:300]}")
            except RateLimitError as e:
                rate_limit_count += 1
                if rate_limit_count <= MAX_429_RETRIES:
                    await asyncio.sleep(min(e.retry_after, 5.0))
                    continue
                raise ProviderError(f"Rate limited (429): {e.message[:200]}")
        raise ProviderError(f"Provider failed after {MAX_RETRIES} retries: {last_error}")

    async def _retry_anthropic_stream(self, api_key: str, model: str, messages: list[dict], *, temperature: float = 0.4, response_format: dict | None = None) -> AsyncGenerator[str, None]:
        """Anthropic stream with retry on connection errors and 429 rate limits.
        Raises ProviderError if all retries exhausted (for rotating retry)."""
        last_error = None
        rate_limit_count = 0
        for attempt in range(MAX_RETRIES):
            try:
                async for chunk in self._anthropic_stream(api_key, model, messages, temperature=temperature, response_format=response_format):
                    yield chunk
                return
            except (httpx.ConnectError, httpx.ReadTimeout, httpx.RemoteProtocolError) as e:
                last_error = e
                if attempt < MAX_RETRIES - 1:
                    await asyncio.sleep(INITIAL_BACKOFF * (2 ** attempt))
                    continue
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 429:
                    rate_limit_count += 1
                    if rate_limit_count <= MAX_429_RETRIES:
                        retry_after = e.response.headers.get("Retry-After", "5")
                        try:
                            wait = min(float(retry_after), 5.0)
                        except ValueError:
                            wait = INITIAL_BACKOFF * (2 ** attempt)
                        last_error = e
                        await asyncio.sleep(wait)
                        continue
                    raise ProviderError(f"Rate limited (429) after {rate_limit_count} retries: {e.response.text[:200]}")
                if e.response.status_code >= 500 and attempt < MAX_RETRIES - 1:
                    last_error = e
                    await asyncio.sleep(INITIAL_BACKOFF * (2 ** attempt))
                    continue
                raise ProviderError(f"API error {e.response.status_code}: {e.response.text[:300]}")
            except RateLimitError as e:
                rate_limit_count += 1
                if rate_limit_count <= MAX_429_RETRIES:
                    await asyncio.sleep(min(e.retry_after, 5.0))
                    continue
                raise ProviderError(f"Rate limited (429): {e.message[:200]}")
        raise ProviderError(f"Provider failed after {MAX_RETRIES} retries: {last_error}")

    async def _mock_stream(self, messages: list[dict]) -> AsyncGenerator[str, None]:
        """Mock streaming that yields word by word."""
        task = messages[-1]["content"] if messages else ""
        mock_response = f"""## Example response

This sample shows how a direction can take shape in the studio. Connect an AI provider in Settings for responses developed from your brief and references.

## A direction to explore

**A place you come to know.**

Build the brand around the details that make an encounter personal: people with a point of view, knowledge rooted in the neighbourhood, and small acts of care that earn a return visit.

## Make the idea credible

1. Identify a specific audience tension the brand can resolve.
2. Find a local truth competitors cannot easily borrow.
3. Translate the promise into one observable experience.
4. Test the direction against the brief before refining the language.

## Your starting question

```text
{task[:1000]}
```

## Continue the work

Use this as an example of structure. Connect your preferred provider to explore directions for this project, then save and review the thinking worth developing.

"""
        words = mock_response.split(" ")
        for i, word in enumerate(words):
            yield word + (" " if i < len(words) - 1 else "")
            if i % 5 == 0:
                await asyncio.sleep(0.05)

    async def _openai_compatible_stream(self, url: str, api_key: str, model: str, messages: list[dict], *, temperature: float = 0.4, response_format: dict | None = None) -> AsyncGenerator[str, None]:
        """Streaming for OpenAI-compatible APIs (OpenAI, DeepSeek, Qwen, OpenRouter)."""
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        if "openrouter.ai" in url:
            settings = get_settings()
            headers["HTTP-Referer"] = settings.openrouter_referer
            headers["X-Title"] = "BrandStack Studio"
        body: dict = {"model": model, "messages": messages, "temperature": temperature, "stream": True}
        if response_format:
            body["response_format"] = response_format
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=10, read=120, write=30, pool=10)) as client:
            async with client.stream(
                "POST",
                url,
                headers=headers,
                json=body
            ) as response:
                if response.status_code == 429:
                    resp_body = await response.aread()
                    retry_after = float(response.headers.get("Retry-After", "5"))
                    raise RateLimitError(resp_body.decode()[:300], retry_after)
                if response.status_code >= 400:
                    resp_body = await response.aread()
                    raise ProviderError(f"API error {response.status_code}: {resp_body.decode()[:500]}")
                buffer = ""
                async for chunk in response.aiter_bytes():
                    buffer += chunk.decode()
                    while "\n" in buffer:
                        line, buffer = buffer.split("\n", 1)
                        line = line.strip()
                        if not line or not line.startswith("data: "):
                            continue
                        data = line[6:]
                        if data == "[DONE]":
                            return
                        try:
                            parsed = json.loads(data)
                            choices = parsed.get("choices", [])
                            if not choices:
                                continue
                            delta = choices[0].get("delta", {})
                            content = delta.get("content", "")
                            if content:
                                yield content
                        except json.JSONDecodeError:
                            continue

    async def _anthropic_stream(self, api_key: str, model: str, messages: list[dict], *, temperature: float = 0.4, response_format: dict | None = None) -> AsyncGenerator[str, None]:
        """Streaming for Anthropic Claude API."""
        settings = get_settings()
        system = "\n".join([m["content"] for m in messages if m["role"] == "system"])
        anthropic_messages = [{"role": m["role"], "content": m["content"]} for m in messages if m["role"] != "system"]
        body: dict = {
            "model": model,
            "max_tokens": settings.anthropic_max_tokens,
            "temperature": temperature,
            "system": system,
            "messages": anthropic_messages,
            "stream": True
        }
        if response_format:
            body["response_format"] = response_format
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=10, read=120, write=30, pool=10)) as client:
            async with client.stream(
                "POST",
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json"
                },
                json=body
            ) as response:
                if response.status_code == 429:
                    resp_body = await response.aread()
                    retry_after = float(response.headers.get("Retry-After", "5"))
                    raise RateLimitError(resp_body.decode()[:300], retry_after)
                if response.status_code >= 400:
                    resp_body = await response.aread()
                    raise ProviderError(f"API error {response.status_code}: {resp_body.decode()[:500]}")
                buffer = ""
                async for chunk in response.aiter_bytes():
                    buffer += chunk.decode()
                    while "\n" in buffer:
                        line, buffer = buffer.split("\n", 1)
                        line = line.strip()
                        if not line or not line.startswith("data: "):
                            continue
                        data = line[6:]
                        try:
                            parsed = json.loads(data)
                            event_type = parsed.get("type", "")
                            if event_type == "content_block_delta":
                                delta = parsed.get("delta", {})
                                text = delta.get("text", "")
                                if text:
                                    yield text
                            elif event_type == "message_stop":
                                return
                        except json.JSONDecodeError:
                            continue
