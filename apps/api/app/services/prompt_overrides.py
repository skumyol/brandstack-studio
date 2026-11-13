"""Resolve a user's active prompt override for a workflow step.

Overrides are managed in Settings → AI (``/prompt-templates``). The active
version for a step key is layered on top of the generated step playbook by
``build_chat_prompt(step_override=...)``.
"""
from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.models import PromptTemplate

log = logging.getLogger(__name__)

MAX_OVERRIDE_CHARS = 6000


def get_active_step_override(db: Session, user_id: int | None, workflow_step: str) -> str:
    if not user_id or not workflow_step:
        return ""
    try:
        row = (
            db.query(PromptTemplate)
            .filter(
                PromptTemplate.user_id == user_id,
                PromptTemplate.key == workflow_step,
                PromptTemplate.is_active == True,  # noqa: E712
            )
            .order_by(PromptTemplate.version.desc())
            .first()
        )
    except Exception as e:  # never block chat on an override lookup
        log.warning(f"Prompt override lookup failed: {e}")
        return ""
    return (row.content or "")[:MAX_OVERRIDE_CHARS] if row else ""
