"""Task-aware model routing — auto-selects provider and model based on workflow step.

When provider or model is "auto", this module resolves the best combination
based on the step's cognitive category and which provider keys are available.
"""

from __future__ import annotations

import logging
import re

log = logging.getLogger("brandstack")

# ── Step categories ──────────────────────────────────────────────────────────
# Each workflow step is classified by cognitive complexity:
#   extraction  — factual summarisation, low reasoning (intake, client_review)
#   structured  — needs JSON / structured output (deck_outline, client_email)
#   strategy    — deep reasoning, positioning logic (brand_opportunity, naming)
#   critique    — analytical red-teaming (critique)
#   creative    — high-temperature ideation (brainstorm)

STEP_CATEGORIES: dict[str, str] = {
    "intake": "extraction",
    "context_analysis": "extraction",
    "audience": "strategy",
    "brand_opportunity": "strategy",
    "positioning": "strategy",
    "brand_story": "strategy",
    "pillars": "strategy",
    "naming": "strategy",
    "experience_blueprint": "strategy",
    "design_sensory_cues": "strategy",
    "visual_identity_brief": "strategy",
    "deck_outline": "structured",
    "critique": "critique",
    "client_review": "extraction",
    "client_email": "structured",
    "final_handover": "extraction",
    "brainstorm": "creative",
}

DEFAULT_CATEGORY = "strategy"

# ── Model tiers ──────────────────────────────────────────────────────────────
# Each provider has a "strong" model (deep reasoning) and an "economy" model
# (cheaper / faster). When a provider has only one model, both tiers map to it.

MODEL_TIERS: dict[str, dict[str, str]] = {
    "nvidia": {
        "strong": "mistralai/mistral-large-4-1t-a52b",
        "economy": "mistralai/mistral-large-4-1t-a52b",
        "fast": "mistralai/mistral-large-4-1t-a52b",
    },
    "openrouter": {
        "strong": "deepseek/deepseek-v4-pro-0813",
        "economy": "deepseek/deepseek-v4-pro-0813",
        "fast": "deepseek/deepseek-v4.1-flash",
    },
    "openai": {
        "strong": "gpt-4.1",
        "economy": "gpt-4.1-mini",
        "fast": "gpt-4.1-mini",
    },
    "anthropic": {
        "strong": "claude-3-5-sonnet-latest",
        "economy": "claude-3-5-sonnet-latest",
    },
    "deepseek": {
        "strong": "deepseek-reasoner",
        "economy": "deepseek-chat",
        "fast": "deepseek-chat",
    },
    "qwen": {
        "strong": "qwen-max",
        "economy": "qwen-plus",
        "fast": "qwen-plus",
    },
}

# ── Provider priority by category ────────────────────────────────────────────
# Best-first ordering per category, used by the "category" routing policy.

CATEGORY_PROVIDER_PRIORITY: dict[str, list[str]] = {
    "strategy": ["openai", "anthropic", "nvidia", "qwen", "deepseek", "openrouter"],
    "critique": ["anthropic", "openai", "nvidia", "deepseek", "qwen", "openrouter"],
    "extraction": ["deepseek", "qwen", "nvidia", "openai", "openrouter"],
    "structured": ["openai", "deepseek", "qwen", "nvidia", "openrouter"],
    "creative": ["nvidia", "anthropic", "openai", "qwen", "deepseek", "openrouter"],
}

# ── Routing policy ───────────────────────────────────────────────────────────
# "openrouter_first" (default): when an OpenRouter key exists, Auto always uses
#   it — one bill, one rate-limit pool, predictable cost. Other providers follow
#   in category order.
# "category": Auto uses the category's best-first list above, so strategy goes
#   to OpenAI, critique to Anthropic, extraction to DeepSeek, creative to NVIDIA
#   whenever those keys exist.
# Set via MODEL_ROUTING_POLICY.

ROUTING_POLICIES = ("openrouter_first", "category")
DEFAULT_ROUTING_POLICY = "openrouter_first"


def _with_openrouter_first(priority: list[str]) -> list[str]:
    return ["openrouter"] + [p for p in priority if p != "openrouter"]


def provider_priority(category: str, policy: str | None = None) -> list[str]:
    """Best-first provider list for a category under the given routing policy."""
    if policy is None:
        from app.core.config import get_settings
        policy = get_settings().model_routing_policy
    if policy not in ROUTING_POLICIES:
        log.warning(f"Unknown MODEL_ROUTING_POLICY={policy!r}; using {DEFAULT_ROUTING_POLICY}")
        policy = DEFAULT_ROUTING_POLICY
    base = CATEGORY_PROVIDER_PRIORITY.get(category, CATEGORY_PROVIDER_PRIORITY[DEFAULT_CATEGORY])
    return _with_openrouter_first(base) if policy == "openrouter_first" else list(base)


# ── Turn types ───────────────────────────────────────────────────────────────
# "deliverable": full step output, rewrites, critiques — category tier applies.
# "quick": simple acknowledgements and automatic self-critique — the "fast"
#   tier (non-reasoning or low-latency model) keeps time-to-first-text low.
#   Provider priority is unchanged; only the model within the provider differs.
TURN_TYPES = ("deliverable", "quick")


# ── Tier selection by category ───────────────────────────────────────────────

CATEGORY_TIER: dict[str, str] = {
    "extraction": "economy",
    "structured": "strong",
    "strategy": "strong",
    "critique": "strong",
    "creative": "strong",
}


def get_step_category(workflow_step: str) -> str:
    return STEP_CATEGORIES.get(workflow_step, DEFAULT_CATEGORY)


def resolve_model(
    provider: str,
    model: str,
    workflow_step: str,
    available_providers: list[str],
    agent: str = "",
    policy: str | None = None,
    turn: str = "deliverable",
) -> tuple[str, str]:
    """Resolve (provider, model) for a chat request.

    - If agent is "hermes": bypass normal routing, return ("hermes", "hermes-general").
    - If provider is "auto": pick best available provider for the step category
      under the routing policy (MODEL_ROUTING_POLICY unless `policy` is given).
    - If model is "auto": pick the right tier from the (resolved) provider.
    - Otherwise: return as-is (user's explicit choice).
    """
    if agent == "hermes":
        return "hermes", "hermes-general"

    if provider == "mock" or (provider != "auto" and model != "auto"):
        return provider, model

    category = get_step_category(workflow_step)
    tier = "fast" if turn == "quick" else CATEGORY_TIER.get(category, "strong")

    # Resolve provider
    if provider == "auto":
        priority = provider_priority(category, policy)
        resolved_provider = next(
            (p for p in priority if p in available_providers),
            available_providers[0] if available_providers else "mock",
        )
    else:
        resolved_provider = provider

    # Resolve model
    if model == "auto":
        tiers = MODEL_TIERS.get(resolved_provider, {})
        resolved_model = tiers.get(tier) or tiers.get("economy" if tier == "fast" else "strong") or tiers.get("strong", "")
        if not resolved_model:
            # Fallback to PROVIDER_DEFAULT_MODEL
            from app.services.model_router import PROVIDER_DEFAULT_MODEL
            resolved_model = PROVIDER_DEFAULT_MODEL.get(resolved_provider, "mock-brandstack")
    else:
        resolved_model = model

    log.info(
        f"Model routing: step={workflow_step} category={category} tier={tier} "
        f"→ {resolved_provider}/{resolved_model}"
    )
    return resolved_provider, resolved_model


# Only known low-reasoning follow-ups qualify for the fast tier. Length and
# question syntax do not measure complexity ("Why?", "Any cultural risks?"),
# especially for languages without spaces. Ambiguous requests keep the step tier.
_QUICK_PATTERN = re.compile(
    r"(?:thanks|thank you|ok(?:ay)?|got it|understood|noted|sounds good|"
    r"(?:ok(?:ay)?[, ]+)?(?:shorter|more concise)(?: please)?|"
    r"谢谢|謝謝|多謝|好的|收到|明白(?:了)?)",
    re.IGNORECASE,
)


QUICK_MAX_WORDS = 25

_WORK_REQUEST = re.compile(
    r'\b(?:draft|write|rewrite|create|develop|produce|generate|revise|deliverable|red[- ]team)\b|'
    r'(?:撰寫|撰写|重寫|重写|起草|生成|製作|制作|完整方案)', re.IGNORECASE,
)


def is_analytical_question(user_message: str) -> bool:
    """A question is not a full step deliverable merely because its answer is long."""
    text = (user_message or '').strip()
    return bool(text and not _WORK_REQUEST.search(text) and (
        text.endswith(('?', '？')) or re.match(r'^(?:which|what|why|how|who|where|when)\b|^(?:哪些|哪個|哪个|為什麼|为什么|如何)', text, re.IGNORECASE)
    ))


def classify_turn(user_message: str, has_history: bool = True) -> str:
    """Use the fast tier only for known simple follow-ups in an ongoing thread.

    Opening messages, questions, analysis, deliverables and unrecognised text keep the workflow
    step's normal tier. A pinned model is still respected by resolve_model.
    """
    text = (user_message or "").strip().rstrip(".!。！")
    if not has_history or len(text.split()) > QUICK_MAX_WORDS:
        return "deliverable"
    return "quick" if _QUICK_PATTERN.fullmatch(text) else "deliverable"
