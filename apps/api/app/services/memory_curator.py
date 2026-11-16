"""Memory Curator: turns conversation into validated project-knowledge patches.

The LLM only *proposes*. Everything that decides authority is deterministic:
- an op is auto-accepted as `user_stated` only when its `quote` is a verbatim
  substring of the user's own message;
- anything else stays an inferred proposal;
- the application (knowledge.commit_patch) enforces confirmed-decision
  protection and revision checks.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from sqlalchemy.orm import Session

from app.models import ChatMessage, KnowledgeRecord, Project, User
from app.services import knowledge as kn
from app.services.agent_roles import get_role_config, resolve_role_model
from app.services.jobs import JobContext, handler
from app.services.agent_prompts import apply_role_instructions
from app.services.model_router import ModelRouter

log = logging.getLogger("brandstack")

_TRIVIAL = re.compile(r"^\s*(thanks?|thank you|ok(ay)?|got it|great|cool|yes|no|sounds good|continue|go on|hi|hello)\W*$", re.I)
MAX_OPS = 8


def is_material(text: str) -> bool:
    """Cheap gate: skip greetings/acks so the curator runs only when relevant."""
    t = (text or "").strip()
    return len(t) >= 25 and not _TRIVIAL.match(t)


# An automatic revision needs an explicit correction cue in the user's own message. Without one the model's
# "this replaces that" judgement is too variable (same messages: 0 revisions in one run, 14 in another), so the
# change is held as a proposal and surfaced for a yes/no in chat.
_CORRECTION_CUE = re.compile(
    r"\b(actually|instead|rather than|no longer|not anymore|change (?:it|that|this|the)|changed? my mind|scrap|forget (?:that|it)|"
    r"correction|to correct|update(?:d)? (?:to|it)|on second thought|replace(?:d)? (?:it|that|with)|rename|"
    r"not (?:x|y)\b|isn't|aren't|wasn't|won't|should be|has changed|have changed|switch(?:ed)? to|make it)\b", re.I)


def has_correction_cue(message: str) -> bool:
    return bool(_CORRECTION_CUE.search(message or ""))


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip().lower()


def _slug(subject: str) -> str:
    return re.sub(r"[^a-z0-9_.]+", "_", (subject or "").strip().lower()).strip("_")[:128]


def build_prompt(project: Project, records: list[KnowledgeRecord], pending: list[KnowledgeRecord],
                 allowed_subjects: list[str], history: list[dict], message: str) -> list[dict]:
    known = [{"id": r.id, "subject": r.subject, "category": r.category, "content": r.content,
              "authority": r.authority} for r in records]
    open_items = [{"id": r.id, "subject": r.subject, "content": r.content} for r in pending]
    system = (
        "You are the Memory Curator for a brand-strategy project. Extract ONLY durable project knowledge from the "
        "latest user message: facts, constraints, preferences, decisions, hypotheses. Ignore chit-chat and your own "
        "earlier suggestions. Detect corrections: if the user revises something already known, emit a `revise` op "
        "with that record's id instead of a duplicate `add`.\n"
        "Return JSON only: {\"ops\": [{\"op\": \"add\"|\"revise\", \"subject\": str, \"category\": "
        "\"fact|constraint|preference|decision|hypothesis\", \"content\": str, \"quote\": str, \"target_id\": int|null, "
        "\"reason\": str}]}.\n"
        "`quote` MUST be copied verbatim from the user's message that supports the op; use \"\" if the knowledge is "
        "your inference rather than something the user said. Prefer these subjects when they fit: "
        + ", ".join(allowed_subjects) + ". Max 8 ops. Return {\"ops\": []} when nothing durable was said."
    )
    user = json.dumps({
        "project": {"name": project.name, "type": project.project_type, "market": project.market},
        "known_knowledge": known, "open_questions": open_items,
        "recent_messages": history[-6:], "latest_user_message": message,
    }, ensure_ascii=False)
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def parse_ops(raw: str) -> list[dict[str, Any]]:
    cleaned = (raw or "").strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    try:
        data = json.loads(cleaned)
    except Exception:
        return []
    ops = data.get("ops") if isinstance(data, dict) else None
    return [o for o in ops if isinstance(o, dict)] if isinstance(ops, list) else []


def validate_ops(raw_ops: list[dict], message: str, db: Session, project_id: int,
                 message_id: int | None) -> list[dict[str, Any]]:
    """Deterministic validation + authority assignment. Drops anything malformed."""
    msg_norm = _norm(message)
    active = {r.id: r for r in kn.active_records(db, project_id)}
    out: list[dict[str, Any]] = []
    for o in raw_ops[:MAX_OPS]:
        kind = o.get("op")
        content = (o.get("content") or "").strip()
        category = o.get("category") if o.get("category") in kn.CATEGORIES - {"proposal"} else "fact"
        if kind not in {"add", "revise"} or not content:
            continue
        quote = _norm(o.get("quote") or "")
        from_user = bool(quote) and len(quote) >= 8 and quote in msg_norm
        op: dict[str, Any] = {
            "op": kind, "content": content, "category": category, "reason": (o.get("reason") or "")[:500],
            "source_type": "user_message", "source_ref": {"message_id": message_id, "quote": o.get("quote", "")[:300]},
            "authority": "user_stated" if from_user else "inferred",
            "status": "accepted" if from_user else "proposed",
        }
        if kind == "revise":
            tid = o.get("target_id")
            if tid not in active:
                continue  # cannot revise something that is not live
            op["target_id"] = tid
            category = active[tid].category
            if not has_correction_cue(message):
                op["status"] = "proposed"  # an unmarked "revision" is held for confirmation
        else:
            subject = _slug(o.get("subject", ""))
            if not subject:
                continue
            op["subject"] = subject
        # Decisions are consequential: even the user's own words ("let's go with X") are held for an explicit
        # confirmation in chat instead of silently becoming settled. (Real-project shadow pilot: 18 of 56 ops
        # were decisions.) Facts, constraints and preferences still apply directly.
        if category == "decision":
            op["status"] = "proposed"
        out.append(op)
    return out


async def _complete(db: Session, user: User, messages: list[dict], usage: dict) -> str:
    keys = list(ModelRouter(db, user)._get_all_keys().keys())
    provider, model = resolve_role_model(db, user, "memory_curator", keys)
    rf = {"type": "json_object"} if provider in {"openai", "deepseek", "qwen", "openrouter"} else None
    from app.services.llm_retry import with_retry
    return await with_retry(lambda: ModelRouter(db, user).complete(
        provider, model, messages, temperature=0.1, response_format=rf, usage=usage), attempt_sec=90, label="curator")


async def curate(db: Session, user: User, project: Project, *, message: str,
                 message_id: int | None = None, mode: str | None = None) -> dict[str, Any]:
    cfg = get_role_config(db, user, "memory_curator")
    mode = mode or cfg.mode
    if not cfg.enabled or mode == "off":
        return {"mode": "off", "ops": [], "committed": []}
    if not is_material(message):
        return {"mode": mode, "skipped": "not_material", "ops": [], "committed": []}

    base = kn.current_revision(db, project.id)
    rows = db.query(ChatMessage).filter(ChatMessage.project_id == project.id, ChatMessage.agent != "brainstorm") \
        .order_by(ChatMessage.id.desc()).limit(8).all()
    history = [{"role": r.role, "content": r.content[:600]} for r in reversed(rows)]
    from app.services.prompts import get_brief_fields
    subjects = [f["key"] for s in get_brief_fields(project.project_type) for f in s["fields"]]
    prompt = build_prompt(project, kn.active_records(db, project.id), kn.pending_proposals(db, project.id),
                          subjects, history, message)
    prompt = apply_role_instructions(db, user, "memory_curator", prompt)
    raw = await _complete(db, user, prompt, {"project_id": project.id, "agent": "memory_curator",
                                             "workflow_step": "memory"})
    ops = validate_ops(parse_ops(raw), message, db, project.id, message_id)
    if not ops:
        return {"mode": mode, "ops": [], "committed": []}
    if mode == "shadow":
        return {"mode": "shadow", "ops": ops, "committed": [], "base_revision": base}
    out = kn.commit_patch(db, project, ops, base_revision=base, actor="memory_curator",
                          summary=f"Memory Curator: {len(ops)} change(s) from message")
    return {"mode": "apply", "ops": ops, "base_revision": base, "revision": out["revision"],
            "committed": [{"id": r.id, "subject": r.subject, "status": r.status,
                           "conflicts_with_id": r.conflicts_with_id} for r in out["records"]]}


@handler("memory.curate")
async def _job(ctx: JobContext) -> dict[str, Any]:
    project = ctx.db.get(Project, ctx.job.project_id)
    if not project or not ctx.user:
        return {"skipped": "missing_project_or_user"}
    return await curate(ctx.db, ctx.user, project, message=ctx.payload.get("message", ""),
                        message_id=ctx.payload.get("message_id"))
