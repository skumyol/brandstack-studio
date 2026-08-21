"""Task-aware model routing — auto-selects provider and model based on workflow step.

When provider or model is "auto", this module resolves the best combination
based on the step's cognitive category and which provider keys are available.
"""

from __future__ import annotations

import logging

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
        "strong": "mistralai/mistral-large-3-675b-instruct-2512",
        "economy": "mistralai/mistral-medium-3.5-128b",
    },
    "openrouter": {
        "strong": "deepseek/deepseek-v4-pro-0813",
        "economy": "deepseek/deepseek-v4-pro-0813",
    },
    "openai": {
        "strong": "gpt-4.1",
        "economy": "gpt-4.1-mini",
    },
    "anthropic": {
        "strong": "claude-3-5-sonnet-latest",
        "economy": "claude-3-5-sonnet-latest",
    },
    "deepseek": {
        "strong": "deepseek-reasoner",
        "economy": "deepseek-chat",
    },
    "qwen": {
        "strong": "qwen-max",
        "economy": "qwen-plus",
    },
}

# ── Provider priority by category ────────────────────────────────────────────
# Best-first ordering. Resolution picks the first available provider.

PROVIDER_PRIORITY: dict[str, list[str]] = {
    "strategy": ["openrouter", "openai", "anthropic", "nvidia", "qwen", "deepseek"],
    "critique": ["openrouter", "anthropic", "openai", "nvidia", "deepseek", "qwen"],
    "extraction": ["openrouter", "deepseek", "qwen", "nvidia", "openai"],
    "structured": ["openrouter", "openai", "deepseek", "qwen", "nvidia"],
    "creative": ["openrouter", "nvidia", "anthropic", "openai", "qwen", "deepseek"],
}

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
) -> tuple[str, str]:
    """Resolve (provider, model) for a chat request.

    - If agent is "hermes": bypass normal routing, return ("hermes", "hermes-general").
    - If provider is "auto": pick best available provider for the step category.
    - If model is "auto": pick the right tier from the (resolved) provider.
    - Otherwise: return as-is (user's explicit choice).
    """
    if agent == "hermes":
        return "hermes", "hermes-general"

    if provider == "mock" or (provider != "auto" and model != "auto"):
        return provider, model

    category = get_step_category(workflow_step)
    tier = CATEGORY_TIER.get(category, "strong")

    # Resolve provider
    if provider == "auto":
        priority = PROVIDER_PRIORITY.get(category, PROVIDER_PRIORITY[DEFAULT_CATEGORY])
        resolved_provider = next(
            (p for p in priority if p in available_providers),
            available_providers[0] if available_providers else "mock",
        )
    else:
        resolved_provider = provider

    # Resolve model
    if model == "auto":
        tiers = MODEL_TIERS.get(resolved_provider, {})
        resolved_model = tiers.get(tier, tiers.get("strong", ""))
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
