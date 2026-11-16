"""Strategy Critic + Lead reconciliation.

Deterministic checks run first (basis present, stale inputs, reuse of rejected
directions, violating a confirmed "avoid ..." constraint). The LLM adds
judgement on differentiation, evidence and feasibility. The verdict is derived
from the issues, not trusted from the model. The Lead Strategist then revises or
defends; only unresolved or defended high-severity issues reach the user.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import Artifact, ArtifactCritique, KnowledgeRecord, Project, ResearchNote, User
from app.services import artifacts as A
from app.services import jobs
from app.services import knowledge as kn
from app.services.agent_roles import get_role_config, resolve_role_model
from app.services.jobs import JobContext, handler
from app.services.agent_prompts import apply_role_instructions
from app.services.model_router import ModelRouter
from app.services.tools import gather_tool_evidence

log = logging.getLogger("brandstack")
SEVERITIES = {"high", "medium", "low"}
DIMENSIONS = {"differentiation", "evidence", "consistency", "feasibility", "premature_convergence", "other"}
_TOK = re.compile(r"[a-z0-9]{3,}")
_AVOID = re.compile(r"^(?:avoid|no|never|do not use|don't use|not)\s+(.{6,})$", re.I)


def _tokens(t: str) -> set[str]:
    return set(_TOK.findall((t or "").lower()))


def deterministic_issues(db: Session, art: Artifact, text: str, basis: dict) -> list[dict]:
    issues: list[dict] = []
    low = text.lower()
    if not basis.get("knowledge_ids") and not basis.get("research_note_ids"):
        issues.append({"severity": "medium", "dimension": "evidence", "source": "rule",
                       "rationale": "The draft is not grounded in any project knowledge or research.",
                       "suggestion": "Tie claims to confirmed project facts or run research first."})
    if art.stale:
        issues.append({"severity": "medium", "dimension": "consistency", "source": "rule",
                       "rationale": f"Inputs changed since this was drafted: {art.stale_reason.splitlines()[-1] if art.stale_reason else ''}",
                       "suggestion": "Re-check against the latest decisions."})
    for r in kn.active_records(db, art.project_id):
        if r.category == "constraint" and r.authority in {"user_confirmed", "user_stated"}:
            m = _AVOID.match(r.content.strip())
            if m:
                phrase = m.group(1).strip().rstrip(".").lower()
                core = " ".join(phrase.split()[:2])  # the leading words carry the idea ("conventional luxury")
                if core and core in low:
                    issues.append({"severity": "high", "dimension": "consistency", "source": "rule", "hard": True,
                                   "rationale": f"Uses '{core}', which conflicts with the constraint: {r.content}",
                                   "suggestion": "Remove or reframe this language."})
    doc = _tokens(text)
    for r in db.query(KnowledgeRecord).filter(KnowledgeRecord.project_id == art.project_id,
                                              KnowledgeRecord.status == "rejected", KnowledgeRecord.category == "decision").all():
        rt = _tokens(r.content)
        if len(rt) >= 3 and len(rt & doc) / len(rt) >= 0.8:
            issues.append({"severity": "high", "dimension": "consistency", "source": "rule",
                           "rationale": f"Echoes a direction the user already rejected: '{r.content}'" + (f" ({r.reason})" if r.reason else ""),
                           "suggestion": "Take a different angle or explain what changed."})
    return issues


def verdict_for(issues: list[dict]) -> str:
    if any(i.get("hard") for i in issues):
        return "block"
    if any(i["severity"] == "high" for i in issues):
        return "revise"
    return "revise" if any(i["severity"] == "medium" for i in issues) else "pass"


def parse_llm_issues(raw: str) -> tuple[list[dict], list[str]]:
    s = (raw or "").strip()
    if s.startswith("```"):
        s = s.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    try:
        d = json.loads(s)
    except Exception:
        return [], []
    issues = []
    for i in (d.get("issues") or [])[:8] if isinstance(d, dict) else []:
        if not isinstance(i, dict) or not (i.get("rationale") or "").strip():
            continue
        issues.append({"severity": i.get("severity") if i.get("severity") in SEVERITIES else "medium",
                       "dimension": i.get("dimension") if i.get("dimension") in DIMENSIONS else "other",
                       "rationale": i["rationale"].strip()[:800], "suggestion": (i.get("suggestion") or "")[:600], "source": "llm"})
    missing = [m for m in (d.get("missing_evidence") or []) if isinstance(m, str)][:8] if isinstance(d, dict) else []
    return issues, missing


async def run_critique(db: Session, user: User, project: Project, art: Artifact,
                       allowed_tools: list[str] | None = None) -> ArtifactCritique:
    row = A.version_row(db, art)
    base_version = row.version
    secs = A.sections_of(row)
    text = A.to_markdown(art, secs)
    basis = json.loads(row.basis_json or "{}")
    issues = deterministic_issues(db, art, text, basis)
    missing: list[str] = []
    cfg = get_role_config(db, user, "strategy_critic")
    if cfg.enabled and cfg.mode != "off":
        keys = list(ModelRouter(db, user)._get_all_keys().keys())
        provider, model = resolve_role_model(db, user, "strategy_critic", keys)
        notes = db.query(ResearchNote).filter(ResearchNote.project_id == project.id, ResearchNote.status == "done") \
            .order_by(ResearchNote.id.desc()).limit(3).all()
        sibs = [{"title": a.title, "status": a.status} for a in db.query(Artifact).filter(
            Artifact.project_id == project.id, Artifact.kind == art.kind, Artifact.id != art.id).all()]
        msgs = [{"role": "system", "content": (
            "You are the Strategy Critic. Challenge the draft: Is it truly distinctive against competitors? Supported by "
            "evidence or mostly assertion? Does it reflect commercial and audience reality? Does it contradict a confirmed "
            "decision? Is it converging too early on one direction? What evidence could overturn it? Be specific and "
            "concise; do not praise. Return JSON only: {\"issues\": [{\"severity\": \"high|medium|low\", \"dimension\": "
            "\"differentiation|evidence|consistency|feasibility|premature_convergence\", \"rationale\": str, \"suggestion\": str}], "
            "\"missing_evidence\": [str]}.")},
            {"role": "user", "content": json.dumps({
                "draft": text[:9000], "project_knowledge": kn.context_block(db, project.id, 3500),
                "research": [n.summary[:500] for n in notes], "other_directions": sibs}, ensure_ascii=False)}]
        msgs = apply_role_instructions(db, user, "strategy_critic", msgs)
        msgs, _, _ = await gather_tool_evidence(
            msgs, db=db, user=user, project_id=project.id, router=ModelRouter(db, user),
            provider=provider, model=model, role="strategy_critic", workflow_step="critique",
            allowed_tools=allowed_tools,
        )
        from app.services.llm_retry import with_retry
        raw = await with_retry(lambda: ModelRouter(db, user).complete(
            provider, model, msgs, temperature=0.3,
            usage={"project_id": project.id, "agent": "strategy_critic", "workflow_step": "critique"}),
            attempt_sec=150, label="critic")
        llm_issues, missing = parse_llm_issues(raw)
        issues += llm_issues
    db.refresh(art)
    if art.current_version != base_version:
        raise A.StaleArtifact(base_version, art.current_version)
    crit = ArtifactCritique(artifact_id=art.id, version=base_version, verdict=verdict_for(issues),
                            issues_json=json.dumps(issues), missing_evidence_json=json.dumps(missing),
                            status="open" if issues else "addressed", surfaced=False, created_at=jobs._now())
    db.add(crit)
    db.commit()
    db.refresh(crit)
    return crit


async def reconcile(db: Session, user: User, project: Project, art: Artifact, crit: ArtifactCritique) -> ArtifactCritique:
    """Lead Strategist answers each issue: revise (accepted) or defend. Accepted sections stay untouched."""
    db.refresh(art)
    if art.current_version != crit.version:
        raise A.StaleArtifact(crit.version, art.current_version)
    issues = json.loads(crit.issues_json)
    if not issues:
        return crit
    row = A.version_row(db, art)
    secs = A.sections_of(row)
    base_version = art.current_version
    raw = await A._lead_llm(db, user, [
        {"role": "system", "content": (
            "You are the Lead Strategist. A critic reviewed your draft. For each issue decide: fix it (stance "
            "\"accepted\") or defend your recommendation with a reason (stance \"defended\"). You may defend; do not "
            "mechanically accept everything. Return JSON only, with \"responses\" FIRST: {\"responses\": [{\"index\": int, "
            "\"stance\": \"accepted|defended\", \"note\": str (one sentence)}], \"sections\": [{\"id\": str, \"body\": str}]}. "
            "In \"sections\" include ONLY sections you actually change, and keep each revised body concise. Never edit "
            "sections whose status is accepted.")},
        {"role": "user", "content": json.dumps({"sections": secs, "issues": list(enumerate(issues)),
                                                "project_knowledge": kn.context_block(db, project.id, 3000)}, ensure_ascii=False)}],
        project.id, "critique_reconcile")
    db.refresh(art)
    if art.current_version != base_version:
        raise A.StaleArtifact(base_version, art.current_version)
    data = A._json(raw)
    changes = {s.get("id"): s.get("body") for s in (data.get("sections") or []) if isinstance(s, dict)}
    revised = False
    for sec in secs:
        body = changes.get(sec["id"])
        if body and str(body).strip() and sec["status"] != "accepted" and str(body).strip() != sec["body"]:
            sec["body"], revised = str(body).strip(), True
    if revised:
        A._write_version(db, art, secs, "lead_strategist", "Revised after strategy critique", base_version=base_version)
        flagged = A._cascade_stale(db, art, f"'{art.title}' was revised after critique")
        db.commit()
        if flagged:
            jobs.emit_event(db, art.project_id, "artifact.stale",
                            {"artifact_ids": flagged, "reason": f"'{art.title}' was revised after critique"})
    stances = {r.get("index"): r for r in (data.get("responses") or []) if isinstance(r, dict)}
    for n, issue in enumerate(issues):
        resp = stances.get(n) or {}
        stance = resp.get("stance") if resp.get("stance") in {"accepted", "defended"} else "unresolved"
        if stance == "accepted" and not revised:
            stance = "unresolved"  # claimed a fix but changed nothing
        issue["stance"], issue["note"] = stance, (resp.get("note") or "")[:600]
        # Hard rule violations cannot be argued away.
        if issue.get("hard") and stance == "defended":
            issue["stance"] = "unresolved"
        issue["surfaced"] = issue["severity"] == "high" and issue["stance"] != "accepted"
    crit.issues_json = json.dumps(issues)
    stances_set = {i["stance"] for i in issues}
    crit.status = "addressed" if stances_set == {"accepted"} else ("defended" if "unresolved" not in stances_set else "open")
    crit.surfaced = any(i["surfaced"] for i in issues)
    # A usage/event commit expires `art`; do not relabel this critique with a
    # newer user version that might have landed after our own revision commit.
    crit.version = base_version + 1 if revised else base_version
    db.commit()
    return crit


async def review_cycle(db: Session, user: User, project: Project, art: Artifact,
                       allowed_tools: list[str] | None = None) -> dict[str, Any]:
    crit = await run_critique(db, user, project, art, allowed_tools=allowed_tools)
    cfg = get_role_config(db, user, "strategy_critic")
    if cfg.enabled and cfg.mode == "apply":
        crit = await reconcile(db, user, project, art, crit)
    db.refresh(art)
    if art.current_version != crit.version:
        raise A.StaleArtifact(crit.version, art.current_version)
    blocked = any(i.get("stance") != "accepted" and i["severity"] == "high" for i in json.loads(crit.issues_json))
    if art.status == "internal_review" and not blocked:
        changed = db.execute(update(Artifact).where(Artifact.id == art.id,
                             Artifact.current_version == crit.version, Artifact.status == "internal_review")
                             .values(status="user_review", updated_at=jobs._now())
                             .execution_options(synchronize_session=False)).rowcount
        if changed != 1:
            db.rollback()
            db.refresh(art)
            raise A.StaleArtifact(crit.version, art.current_version)
        db.commit()
        jobs.emit_event(db, art.project_id, "artifact.ready_for_review", {"artifact_id": art.id, "title": art.title})
    elif blocked:
        jobs.emit_event(db, art.project_id, "artifact.needs_attention", {"artifact_id": art.id, "title": art.title})
    return {"artifact_id": art.id, "verdict": crit.verdict, "critique_id": crit.id, "status": art.status, "surfaced": crit.surfaced}


@handler("critique.run")
async def _job(ctx: JobContext) -> dict[str, Any]:
    spec = ctx.payload.get("spec") or {}
    art = ctx.db.get(Artifact, spec.get("artifact_id"))
    project = ctx.db.get(Project, ctx.job.project_id)
    if not art or not project or art.project_id != project.id or not ctx.user:
        return {"skipped": "missing_artifact_project_or_user"}
    from app.services.delegation import TaskSpec
    task = TaskSpec(**spec)
    return await review_cycle(ctx.db, ctx.user, project, art, allowed_tools=task.allowed_tools)
