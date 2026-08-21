"""Intent classification — auto-routes user messages to the best agent + workflow step.

Uses keyword matching first (fast, no API call), with LLM fallback for ambiguous messages.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Optional

from sqlalchemy.orm import Session

from app.models import User
from app.services.prompts import AGENTS, WORKFLOW_STEPS

log = logging.getLogger("brandstack")

# ── Keyword maps ──────────────────────────────────────────────────────────────

# Map keywords → (agent, workflow_step)
# Ordered by specificity — first match wins.
INTENT_KEYWORDS: list[tuple[list[str], str, str]] = [
    # Naming
    (["name", "naming", "tagline", "slogan", "brand name", "叫什么", "命名"], "naming_director", "naming"),
    # Critique
    (["critique", "red team", "challenge", "weakness", "risk", "问题", "批评", "漏洞"], "red_team_critic", "critique"),
    # Client communication
    (["client email", "client review", "send to client", "client approval", "客户邮件", "客户审阅"], "client_partner", "client_email"),
    (["client", "stakeholder", "approval", "review", "presentation", "客户", "审批"], "client_partner", "client_review"),
    # Experience design
    (["experience", "guest journey", "spatial", "sensory", "service design", "blueprint", "体验", "空间", "感官"], "experience_designer", "experience_blueprint"),
    (["design cue", "visual cue", "sensory cue", "material", "texture", "色彩", "材质"], "experience_designer", "design_sensory_cues"),
    # Visual identity
    (["visual identity", "logo", "typography", "color palette", "brand mark", "视觉", "标志"], "brand_strategist", "visual_identity_brief"),
    # Brand story
    (["brand story", "narrative", "storytelling", "品牌故事", "叙事"], "verbal_identity_writer", "brand_story"),
    # Positioning
    (["positioning", "position", "differentiation", "competitive", "定位", "差异化"], "brand_strategist", "positioning"),
    # Brand opportunity
    (["opportunity", "white space", "gap", "market gap", "机会", "空白"], "brand_strategist", "brand_opportunity"),
    # Audience
    (["audience", "persona", "target", "demographic", "customer profile", "受众", "人群"], "brand_strategist", "audience"),
    # Context analysis
    (["context", "site", "market analysis", "competitor", "landscape", "背景", "市场", "竞品"], "brand_strategist", "context_analysis"),
    # Pillars
    (["pillar", "pillars", "brand pillar", "value pillar", "支柱", "价值"], "brand_strategist", "pillars"),
    # Deck
    (["deck", "slide", "presentation structure", "outline", "PPT", "演示", "幻灯"], "client_partner", "deck_outline"),
    # Handover
    (["handover", "handoff", "final deliverable", "交付", "最终"], "project_manager", "final_handover"),
    # Project management
    (["timeline", "scope", "milestone", "action item", "decision", "进度", "计划", "决策"], "project_manager", "final_handover"),
    # Intake
    (["intake", "brief", "project overview", "start", "begin", "需求", "简介", "开始"], "brand_strategist", "intake"),
    # Copy / verbal
    (["copy", "copywriting", "tone of voice", "messaging", "文案", "语调"], "verbal_identity_writer", "brand_story"),
    # Hospitality
    (["guest", "hotel", "room", "f&b", "restaurant", "wellness", "spa", "check-in", "酒店", "客房", "餐饮"], "hospitality_specialist", "experience_blueprint"),
]


def classify_by_keywords(message: str) -> Optional[tuple[str, str]]:
    """Classify message using keyword matching. Returns (agent, workflow_step) or None."""
    msg_lower = message.lower()
    for keywords, agent, step in INTENT_KEYWORDS:
        for kw in keywords:
            if kw in msg_lower:
                return agent, step
    return None


async def classify_by_llm(
    message: str,
    db: Session,
    user: User,
) -> Optional[tuple[str, str]]:
    """Classify message using LLM. Returns (agent, workflow_step) or None.

    Uses a quick completion call with JSON response format.
    """
    try:
        from app.services.model_router import ModelRouter

        agent_list = ", ".join(f'"{a}"' for a in AGENTS.keys() if a != "hermes")
        step_list = ", ".join(f'"{s[0]}"' for s in WORKFLOW_STEPS)

        system = (
            "You are an intent classifier for a brand strategy workspace. "
            "Given a user message, classify which agent and workflow step should handle it.\n\n"
            f"Valid agents: {agent_list}\n"
            f"Valid steps: {step_list}\n\n"
            'Respond as JSON: {"agent": "...", "workflow_step": "..."}'
        )

        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": f"Classify this message: \"{message[:500]}\""},
        ]

        router = ModelRouter(db, user)
        # Try with auto routing for a cheap/fast model
        from app.services.model_routing import resolve_model
        available = list(router._get_all_keys().keys())
        provider, model = resolve_model("auto", "auto", "intake", available)

        response = await router.complete(
            provider, model, messages,
            temperature=0.0,
            response_format={"type": "json_object"},
        )

        # Parse JSON response
        text = response.strip()
        if text.startswith("```"):
            text = re.sub(r'^```(?:json)?\s*', '', text)
            text = re.sub(r'\s*```$', '', text)

        data = json.loads(text)
        agent = data.get("agent", "")
        step = data.get("workflow_step", "")

        # Validate
        valid_agents = set(AGENTS.keys()) - {"hermes"}
        valid_steps = {s[0] for s in WORKFLOW_STEPS}

        if agent in valid_agents and step in valid_steps:
            return agent, step
        if step in valid_steps:
            # Use step's default agent
            from app.services.prompts import STEP_AGENT_DEFAULTS
            return STEP_AGENT_DEFAULTS.get(step, "brand_strategist"), step
        if agent in valid_agents:
            return agent, "intake"

        return None
    except Exception as e:
        log.debug(f"LLM intent classification failed: {e}")
        return None


async def classify_intent(
    message: str,
    db: Session,
    user: User,
    current_step: str = "",
) -> tuple[str, str]:
    """Classify user message to (agent, workflow_step).

    Strategy:
    1. Keyword matching (fast, no API call)
    2. LLM classification (fallback for ambiguous messages)
    3. Fallback to current step's default agent

    Returns (agent, workflow_step).
    """
    # Try keywords first
    result = classify_by_keywords(message)
    if result:
        log.info(f"Intent classified by keywords: {result}")
        return result

    # Try LLM
    result = await classify_by_llm(message, db, user)
    if result:
        log.info(f"Intent classified by LLM: {result}")
        return result

    # Fallback: use current step's default agent
    from app.services.prompts import STEP_AGENT_DEFAULTS
    agent = STEP_AGENT_DEFAULTS.get(current_step, "brand_strategist")
    log.info(f"Intent fallback to current step: ({agent}, {current_step})")
    return agent, current_step or "intake"
