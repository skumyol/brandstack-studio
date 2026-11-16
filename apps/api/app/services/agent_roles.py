"""Agent roles and per-user model configuration (managed from the admin panel).

Every LLM-backed capability resolves its provider/model here, so the admin can
pick a different model per agent without code changes. Defaults follow the
project policy: workers on DeepSeek/Qwen via OpenRouter; the conversation agent
is "auto" until the admin picks a frontier model.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import AgentRoleSetting, User
from app.services.agent_prompts import DEFAULT_ROLE_PROMPTS, MAX_INSTRUCTION_CHARS
from app.services.agent_tool_policy import ROLE_TOOLS

ROLE_DEFAULTS: dict[str, dict] = {
    "conversation_agent": {"provider": "auto", "model": "auto", "mode": "apply",
                           "label": "Lead Strategist", "kind": "chat"},
    "memory_curator": {"provider": "openrouter", "model": "deepseek/deepseek-v4.1-flash", "mode": "shadow",
                       "label": "Memory Curator", "kind": "chat"},
    "source_analyst": {"provider": "openrouter", "model": "deepseek/deepseek-v4.1-flash", "mode": "apply",
                       "label": "Source Analyst (OCR / vision)", "kind": "vision"},
    # Flash by default: synthesis over supplied sources is extraction-like, and the strong model's latency
    # was erratic in the live pilot (40s to >240s). Admins can still choose the strong model.
    "research_analyst": {"provider": "openrouter", "model": "deepseek/deepseek-v4.1-flash", "mode": "apply",
                         "label": "Research Analyst", "kind": "chat"},
    "strategy_critic": {"provider": "openrouter", "model": "deepseek/deepseek-v4-pro-0813", "mode": "apply",
                        "label": "Strategy Critic", "kind": "chat"},
    "embedding": {"provider": "openrouter", "model": "qwen/qwen3-embedding-8b", "mode": "apply",
                  "label": "Embeddings", "kind": "embedding"},
}
MODES = {"off", "shadow", "apply"}


@dataclass
class RoleConfig:
    role: str
    provider: str
    model: str
    enabled: bool = True
    mode: str = "apply"
    options: dict = field(default_factory=dict)


def _defaults(role: str) -> RoleConfig:
    d = ROLE_DEFAULTS[role]
    return RoleConfig(role, d["provider"], d["model"], True, d["mode"], {})


def get_role_config(db: Session, user: User, role: str) -> RoleConfig:
    if role not in ROLE_DEFAULTS:
        raise KeyError(role)
    row = db.query(AgentRoleSetting).filter(AgentRoleSetting.user_id == user.id, AgentRoleSetting.role == role).first()
    if not row:
        return _defaults(role)
    try:
        opts = json.loads(row.options_json or "{}")
    except Exception:
        opts = {}
    return RoleConfig(role, row.provider, row.model, row.enabled, row.mode, opts if isinstance(opts, dict) else {})


def list_role_configs(db: Session, user: User) -> list[dict]:
    out = []
    for role, d in ROLE_DEFAULTS.items():
        cfg = get_role_config(db, user, role)
        out.append({"role": role, "label": d["label"], "kind": d["kind"], "provider": cfg.provider,
                    "model": cfg.model, "enabled": cfg.enabled, "mode": cfg.mode, "options": cfg.options,
                    "default_provider": d["provider"], "default_model": d["model"],
                    "default_mode": d["mode"], "default_prompt": DEFAULT_ROLE_PROMPTS.get(role, ""),
                    "tools": list(ROLE_TOOLS[role])})
    return out


def save_role_config(db: Session, user: User, role: str, *, provider: str, model: str,
                     enabled: bool, mode: str, options: dict | None = None) -> RoleConfig:
    if role not in ROLE_DEFAULTS:
        raise KeyError(role)
    if mode not in MODES:
        raise ValueError(f"mode must be one of {sorted(MODES)}")
    options = dict(options or {})
    prompt = options.get("prompt_instructions", "")
    if not isinstance(prompt, str):
        raise ValueError("Additional instructions must be text")
    if len(prompt) > MAX_INSTRUCTION_CHARS:
        raise ValueError(f"Additional instructions must be at most {MAX_INSTRUCTION_CHARS} characters")
    if role == "embedding" and prompt.strip():
        raise ValueError("Embedding models do not support prompt instructions")
    if prompt.strip():
        options["prompt_instructions"] = prompt.strip()
    else:
        options.pop("prompt_instructions", None)
    row = db.query(AgentRoleSetting).filter(AgentRoleSetting.user_id == user.id, AgentRoleSetting.role == role).first()
    if not row:
        row = AgentRoleSetting(user_id=user.id, role=role)
        db.add(row)
    row.provider, row.model, row.enabled, row.mode = provider, model, enabled, mode
    row.options_json = json.dumps(options)
    row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    return get_role_config(db, user, role)


def reset_role_config(db: Session, user: User, role: str) -> None:
    db.query(AgentRoleSetting).filter(AgentRoleSetting.user_id == user.id, AgentRoleSetting.role == role).delete()
    db.commit()


def resolve_role_model(db: Session, user: User, role: str, available_providers: list[str]) -> tuple[str, str]:
    """(provider, model) for a role, falling back to mock when no usable key exists.

    A configured provider the user has no key for degrades to another available
    provider's default tier, then to the mock provider (Preview mode).
    """
    from app.services.model_routing import MODEL_TIERS, resolve_model

    cfg = get_role_config(db, user, role)
    provider, model = cfg.provider, cfg.model
    if provider == "mock":
        return provider, model
    if provider == "auto" or model == "auto":
        step = {"conversation_agent": "positioning", "strategy_critic": "critique"}.get(role, "intake")
        return resolve_model(provider, model, step, available_providers)
    if provider not in available_providers:
        for alt in available_providers:
            tiers = MODEL_TIERS.get(alt)
            if tiers:
                return alt, tiers["fast" if role != "conversation_agent" else "strong"]
        return "mock", "mock-model"
    return provider, model


def conversation_override(db: Session, user: User, provider: str, model: str,
                          available_providers: list[str]) -> tuple[str, str] | None:
    """Admin-chosen Lead Strategist model, applied only when the request left
    provider/model on "auto" (an explicit picker choice in the chat always wins)."""
    if provider != "auto" or model != "auto":
        return None
    cfg = get_role_config(db, user, "conversation_agent")
    if not cfg.enabled or cfg.provider in {"auto", "mock"} or cfg.provider not in available_providers:
        return None
    if cfg.model == "auto":
        from app.services.model_routing import MODEL_TIERS
        tiers = MODEL_TIERS.get(cfg.provider, {})
        return (cfg.provider, tiers.get("strong", "")) if tiers.get("strong") else None
    return cfg.provider, cfg.model
