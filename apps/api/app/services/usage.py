"""Usage tracking service — records LLM token usage and cost estimates."""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models import UsageRecord

log = logging.getLogger("brandstack")

# Rough cost per 1M tokens (in cents). Updated periodically.
# Source: provider pricing pages, approximate.
COST_PER_MILLION_TOKENS = {
    "openai": {
        "gpt-4.1": {"input": 200, "output": 800},
        "gpt-4.1-mini": {"input": 40, "output": 160},
    },
    "anthropic": {
        "claude-3-5-sonnet-latest": {"input": 300, "output": 1500},
    },
    "deepseek": {
        "deepseek-chat": {"input": 14, "output": 28},
        "deepseek-reasoner": {"input": 55, "output": 219},
    },
    "qwen": {
        "qwen-plus": {"input": 40, "output": 120},
        "qwen-max": {"input": 160, "output": 640},
    },
    "openrouter": {
        "meta-llama/llama-3.3-70b-instruct:free": {"input": 0, "output": 0},
    },
    "nvidia": {
        "mistralai/mistral-medium-3.5-128b": {"input": 30, "output": 60},
        "mistralai/mistral-large-3-675b-instruct-2512": {"input": 120, "output": 300},
    },
    "mock": {
        "mock-brandstack": {"input": 0, "output": 0},
    },
}

# Default fallback cost
DEFAULT_COST = {"input": 50, "output": 150}

# Storage unit is micro-cents (1/100,000 of a cent) for integer precision.
# 1 dollar = 100 cents = 10,000,000 micro-cents. API responses speak dollars.
MICRO_CENTS_PER_DOLLAR = 10_000_000


def to_dollars(micro_cents: float) -> float:
    """Convert stored micro-cents to dollars for API responses."""
    return round((micro_cents or 0) / MICRO_CENTS_PER_DOLLAR, 6)


def _estimate_cost(provider: str, model: str, input_tokens: int, output_tokens: int) -> float:
    """Estimate cost in micro-cents (1/100,000 of a cent) for storage precision."""
    provider_costs = COST_PER_MILLION_TOKENS.get(provider, {})
    model_costs = provider_costs.get(model, DEFAULT_COST)
    input_cost = (input_tokens / 1_000_000) * model_costs["input"] * 100_000
    output_cost = (output_tokens / 1_000_000) * model_costs["output"] * 100_000
    return int(input_cost + output_cost)


def _count_tokens(text: str) -> int:
    """Estimate token count using tiktoken if available, else char/4 fallback."""
    global _encoder
    if _encoder is None:
        try:
            import tiktoken
            _encoder = tiktoken.get_encoding("cl100k_base")
        except Exception:
            _encoder = False
    if _encoder:
        return len(_encoder.encode(text))
    return len(text) // 4


_encoder = None


def record_usage(
    db: Session,
    user_id: int,
    project_id: int | None,
    provider: str,
    model: str,
    agent: str = "",
    workflow_step: str = "",
    input_tokens: int = 0,
    output_tokens: int = 0,
) -> UsageRecord:
    """Record a usage entry. Caller is responsible for db.commit()."""
    cost = _estimate_cost(provider, model, input_tokens, output_tokens)
    record = UsageRecord(
        user_id=user_id,
        project_id=project_id,
        provider=provider,
        model=model,
        agent=agent,
        workflow_step=workflow_step,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_estimate=cost,
    )
    db.add(record)
    return record


def get_usage_stats(
    db: Session,
    user_id: int,
    days: int = 30,
) -> dict:
    """Get aggregated usage stats for a user."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    records = db.query(UsageRecord).filter(
        UsageRecord.user_id == user_id,
        UsageRecord.created_at >= since,
    ).all()

    total_requests = len(records)
    total_input = sum(r.input_tokens for r in records)
    total_output = sum(r.output_tokens for r in records)
    total_cost = sum(r.cost_estimate for r in records)

    by_provider: dict[str, dict] = {}
    by_model: dict[str, dict] = {}
    by_day: dict[str, dict] = {}

    for r in records:
        prov_key = r.provider
        if prov_key not in by_provider:
            by_provider[prov_key] = {"requests": 0, "input_tokens": 0, "output_tokens": 0, "cost_estimate": 0}
        by_provider[prov_key]["requests"] += 1
        by_provider[prov_key]["input_tokens"] += r.input_tokens
        by_provider[prov_key]["output_tokens"] += r.output_tokens
        by_provider[prov_key]["cost_estimate"] += r.cost_estimate

        model_key = f"{r.provider}/{r.model}"
        if model_key not in by_model:
            by_model[model_key] = {"requests": 0, "input_tokens": 0, "output_tokens": 0, "cost_estimate": 0}
        by_model[model_key]["requests"] += 1
        by_model[model_key]["input_tokens"] += r.input_tokens
        by_model[model_key]["output_tokens"] += r.output_tokens
        by_model[model_key]["cost_estimate"] += r.cost_estimate

        day_key = r.created_at.strftime("%Y-%m-%d")
        if day_key not in by_day:
            by_day[day_key] = {"requests": 0, "input_tokens": 0, "output_tokens": 0, "cost_estimate": 0}
        by_day[day_key]["requests"] += 1
        by_day[day_key]["input_tokens"] += r.input_tokens
        by_day[day_key]["output_tokens"] += r.output_tokens
        by_day[day_key]["cost_estimate"] += r.cost_estimate

    for grouped in (by_provider, by_model, by_day):
        for entry in grouped.values():
            entry["cost_estimate"] = to_dollars(entry["cost_estimate"])

    return {
        "total_requests": total_requests,
        "total_input_tokens": total_input,
        "total_output_tokens": total_output,
        "total_cost_estimate": to_dollars(total_cost),
        "by_provider": by_provider,
        "by_model": by_model,
        "by_day": by_day,
    }
