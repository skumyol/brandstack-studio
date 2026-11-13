import time
import logging
import httpx

log = logging.getLogger("brandstack")

OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"
CACHE_TTL_SEC = 1800  # 30 minutes

_cache: dict = {"fetched_at": 0.0, "models": []}


def cached_image_support(model_id: str) -> bool | None:
    """Return catalog capability, or None before this model has been fetched."""
    model = next((item for item in _cache['models'] if item['id'] == model_id), None)
    return 'image' in model['input_modalities'] if model else None


def _to_float(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _normalize(raw: dict) -> dict:
    arch = raw.get("architecture") or {}
    pricing = raw.get("pricing") or {}
    top = raw.get("top_provider") or {}
    supported = raw.get("supported_parameters") or []
    model_id = raw.get("id", "")
    prompt_per_m = round(_to_float(pricing.get("prompt")) * 1_000_000, 4)
    completion_per_m = round(_to_float(pricing.get("completion")) * 1_000_000, 4)
    return {
        "id": model_id,
        "name": raw.get("name") or model_id,
        "vendor": model_id.split("/", 1)[0] if "/" in model_id else "other",
        "description": (raw.get("description") or "")[:300],
        "context_length": raw.get("context_length") or top.get("context_length") or 0,
        "max_completion_tokens": top.get("max_completion_tokens") or 0,
        "input_modalities": arch.get("input_modalities") or ["text"],
        "output_modalities": arch.get("output_modalities") or ["text"],
        "supports_tools": "tools" in supported,
        "supports_reasoning": "reasoning" in supported or "include_reasoning" in supported,
        "is_free": (prompt_per_m == 0 and completion_per_m == 0) or model_id.endswith(":free"),
        "prompt_price_per_m": prompt_per_m,
        "completion_price_per_m": completion_per_m,
    }


async def list_openrouter_models(force_refresh: bool = False) -> list[dict]:
    """Fetch the live OpenRouter model catalog with a 30-min in-memory cache.
    Returns the last good cache on failure."""
    now = time.time()
    if not force_refresh and _cache["models"] and now - _cache["fetched_at"] < CACHE_TTL_SEC:
        return _cache["models"]
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(OPENROUTER_MODELS_URL)
            resp.raise_for_status()
            data = resp.json().get("data", [])
        _cache["models"] = [_normalize(m) for m in data if m.get("id")]
        _cache["fetched_at"] = now
        log.info(f"OpenRouter model catalog refreshed: {len(_cache['models'])} models")
    except Exception as e:
        log.warning(f"OpenRouter model list fetch failed: {e}")
    return _cache["models"]
