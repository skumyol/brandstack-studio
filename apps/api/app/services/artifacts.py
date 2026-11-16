"""Versioned strategic artifacts: lifecycle, section-aware editing, dependency
awareness and approval that feeds back into project knowledge.

Principles:
- Competing directions coexist (shared `direction_group`); approving one never
  silently deletes the others.
- Changing a decision flags dependents as *potentially outdated*; it never
  rewrites approved material.
- Accepted sections are protected from AI edits and keep their status when
  other sections change.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import (Artifact, ArtifactCritique, ArtifactDependency, ArtifactVersion, KnowledgeRecord,
                        Project, ResearchNote, User)
from app.services import jobs
from app.services import knowledge as kn
from app.services.agent_roles import conversation_override, get_role_config, resolve_role_model
from app.services.jobs import JobContext, handler
from app.services.agent_prompts import apply_role_instructions
from app.services.model_router import ModelRouter

log = logging.getLogger("brandstack")

KINDS = {"research_summary", "competitive_landscape", "audience_insight", "positioning", "value_proposition",
         "brand_dna", "pillars", "narrative", "verbal_identity", "naming", "guest_journey", "deck_narrative", "other"}
STATUSES = ["exploring", "drafting", "internal_review", "user_review", "approved", "superseded"]
TRANSITIONS = {
    "exploring": {"drafting", "superseded"},
    "drafting": {"exploring", "internal_review", "user_review", "superseded"},
    "internal_review": {"drafting", "user_review", "superseded"},
    "user_review": {"drafting", "approved", "superseded"},
    "approved": {"drafting", "superseded"},
    "superseded": {"drafting"},
}
# Default derivations: a narrative is built on positioning, and so on.
DERIVES_FROM = {
    "value_proposition": ["positioning"], "brand_dna": ["positioning"], "pillars": ["positioning", "brand_dna"],
    "narrative": ["positioning"], "verbal_identity": ["positioning", "narrative"], "naming": ["positioning"],
    "guest_journey": ["positioning", "audience_insight"], "deck_narrative": ["positioning", "narrative"],
}
USER = "user"
LEAD_ATTEMPT_SEC = 150


class ArtifactError(ValueError):
    pass


class StaleArtifact(Exception):
    def __init__(self, base: int, current: int):
        super().__init__(f"Artifact moved from version {base} to {current}")
        self.base, self.current = base, current


def _now():
    return jobs._now()


def normalise_sections(raw: Any) -> list[dict]:
    if not isinstance(raw, list) or not raw:
        raise ArtifactError("an artifact needs at least one section")
    out, used = [], set()
    for i, s in enumerate(raw[:40], 1):
        if not isinstance(s, dict) or not str(s.get("body", "")).strip():
            continue
        sid = re.sub(r"[^a-z0-9_-]+", "-", str(s.get("id") or f"s{i}").lower()) or f"s{i}"
        while sid in used:
            sid += "-x"
        used.add(sid)
        out.append({"id": sid, "title": str(s.get("title") or f"Section {i}")[:200], "body": str(s["body"]).strip(),
                    "status": "accepted" if s.get("status") == "accepted" else "draft"})
    if not out:
        raise ArtifactError("an artifact needs at least one non-empty section")
    return out


def version_row(db: Session, art: Artifact, version: int | None = None) -> ArtifactVersion:
    v = version or art.current_version
    row = db.query(ArtifactVersion).filter(ArtifactVersion.artifact_id == art.id, ArtifactVersion.version == v).first()
    if not row:
        raise ArtifactError(f"version {v} not found")
    return row


def sections_of(row: ArtifactVersion) -> list[dict]:
    return json.loads(row.sections_json or "[]")


def to_markdown(art: Artifact, sections: list[dict]) -> str:
    return f"# {art.title}\n\n" + "\n\n".join(f"## {s['title']}\n{s['body']}" for s in sections)


def _basis(db: Session, project_id: int, subjects: set[str] | None = None) -> dict:
    recs = kn.active_records(db, project_id)
    if subjects is not None:
        recs = [r for r in recs if r.subject in subjects]
    notes = [n.id for n in db.query(ResearchNote).filter(ResearchNote.project_id == project_id, ResearchNote.status == "done").all()]
    return {"revision": kn.current_revision(db, project_id), "subjects": sorted({r.subject for r in recs}),
            "knowledge_ids": [r.id for r in recs], "research_note_ids": notes}


def create_artifact(db: Session, project: Project, kind: str, title: str, sections: list[dict], *, actor: str = USER,
                    direction_group: str = "", status: str = "drafting", depends_on_artifacts: list[int] | None = None,
                    basis_subjects: set[str] | None = None, note: str = "") -> Artifact:
    if kind not in KINDS:
        raise ArtifactError(f"unknown artifact kind {kind!r}")
    if status not in {"exploring", "drafting"}:
        raise ArtifactError("new artifacts start as exploring or drafting")
    secs = normalise_sections(sections)
    art = Artifact(project_id=project.id, kind=kind, title=title[:255], status=status, direction_group=direction_group,
                   created_by=actor, created_at=_now(), updated_at=_now())
    db.add(art)
    db.flush()
    basis = _basis(db, project.id, basis_subjects)
    db.add(ArtifactVersion(artifact_id=art.id, version=1, sections_json=json.dumps(secs), basis_json=json.dumps(basis),
                           author=actor, note=note or "Initial version", created_at=_now()))
    dep_ids = set(depends_on_artifacts or [])
    for k in DERIVES_FROM.get(kind, []):
        latest = (db.query(Artifact).filter(Artifact.project_id == project.id, Artifact.kind == k, Artifact.status == "approved")
                  .order_by(Artifact.id.desc()).first())
        if latest:
            dep_ids.add(latest.id)
    for did in dep_ids:
        other = db.get(Artifact, did)
        if other and other.project_id == project.id and other.id != art.id:
            db.add(ArtifactDependency(artifact_id=art.id, depends_on_artifact_id=did))
    for subj in basis["subjects"]:
        db.add(ArtifactDependency(artifact_id=art.id, depends_on_subject=subj))
    db.commit()
    db.refresh(art)
    return art


def _write_version(db: Session, art: Artifact, sections: list[dict], actor: str, note: str, *,
                   base_version: int) -> ArtifactVersion:
    prev = version_row(db, art, base_version)
    # The version check and increment must be one write: a refresh alone leaves
    # a window for a user edit to land before these captured sections are saved.
    changed = db.execute(update(Artifact).where(Artifact.id == art.id, Artifact.current_version == base_version)
                         .values(current_version=base_version + 1, updated_at=_now())
                         .execution_options(synchronize_session=False)).rowcount
    if changed != 1:
        db.rollback()
        db.refresh(art)
        raise StaleArtifact(base_version, art.current_version)
    db.refresh(art, ["current_version", "updated_at"])
    row = ArtifactVersion(artifact_id=art.id, version=base_version + 1, sections_json=json.dumps(sections),
                          basis_json=prev.basis_json, author=actor, note=note, created_at=_now())
    db.add(row)
    return row


def edit_section(db: Session, art: Artifact, section_id: str, *, body: str | None = None, title: str | None = None,
                 actor: str, base_version: int, note: str = "") -> ArtifactVersion:
    """Change one section. Every other section (text and status) is carried over untouched."""
    if base_version != art.current_version:
        raise StaleArtifact(base_version, art.current_version)
    if art.status == "superseded":
        raise ArtifactError("superseded artifacts are read-only")
    secs = sections_of(version_row(db, art))
    target = next((s for s in secs if s["id"] == section_id), None)
    if not target:
        raise ArtifactError("unknown section")
    if target["status"] == "accepted" and actor != USER:
        raise ArtifactError("accepted sections are protected from AI edits; ask the user to reopen them")
    if body is not None and not body.strip():
        raise ArtifactError("section body cannot be empty")
    changed = False
    if body is not None and body.strip() != target["body"]:
        target["body"], changed = body.strip(), True
    if title is not None and title.strip() and title.strip() != target["title"]:
        target["title"], changed = title.strip()[:200], True
    if not changed:
        return version_row(db, art)
    if target["status"] == "accepted":
        target["status"] = "draft"  # user changed approved text: needs re-acceptance
    row = _write_version(db, art, secs, actor, note or f"Edited section '{target['title']}'", base_version=base_version)
    if art.status == "approved":
        art.status = "drafting"
    flagged = _cascade_stale(db, art, f"'{art.title}' was edited")
    db.commit()
    if flagged:
        jobs.emit_event(db, art.project_id, "artifact.stale",
                        {"artifact_ids": flagged, "reason": f"'{art.title}' was edited"})
    return row


def accept_section(db: Session, art: Artifact, section_id: str, *, base_version: int, accepted: bool = True) -> ArtifactVersion:
    if base_version != art.current_version:
        raise StaleArtifact(base_version, art.current_version)
    secs = sections_of(version_row(db, art))
    target = next((s for s in secs if s["id"] == section_id), None)
    if not target:
        raise ArtifactError("unknown section")
    target["status"] = "accepted" if accepted else "draft"
    row = _write_version(db, art, secs, USER, f"{'Accepted' if accepted else 'Reopened'} section '{target['title']}'",
                         base_version=base_version)
    db.commit()
    return row


# ── lifecycle ────────────────────────────────────────────────────────────────

def unresolved_high(db: Session, art: Artifact) -> list[dict]:
    out = []
    for c in db.query(ArtifactCritique).filter(ArtifactCritique.artifact_id == art.id, ArtifactCritique.version == art.current_version).all():
        for i in json.loads(c.issues_json):
            if i.get("severity") == "high" and i.get("stance") not in {"accepted"}:
                out.append(i)
    return out


def transition(db: Session, art: Artifact, to: str, *, actor: str, user_id: int | None = None) -> Artifact:
    if to not in STATUSES:
        raise ArtifactError(f"unknown status {to!r}")
    if to not in TRANSITIONS.get(art.status, set()):
        raise ArtifactError(f"cannot move from {art.status} to {to}")
    if to == "approved":
        raise ArtifactError("use approve() so the decision is recorded")
    art.status, art.updated_at = to, _now()
    db.commit()
    if to == "internal_review":
        jobs.enqueue(db, art.project_id, "critique.run", {"spec": {"kind": "critique", "objective": f"Review {art.title}",
                     "artifact_id": art.id}}, key=f"critique:{art.id}:{art.current_version}", timeout_sec=900,
                     user_id=user_id)
    return art


def approve(db: Session, project: Project, art: Artifact, *, reason: str = "",
            set_aside: list[dict] | None = None, override: bool = False) -> Artifact:
    """User approves one artifact. Chosen/rejected directions are recorded as knowledge so the system
    remembers *why*, and dependents of anything replaced are flagged."""
    if art.status != "user_review":
        raise ArtifactError("only artifacts in user review can be approved")
    if not override:
        if art.stale:
            raise ArtifactError("this artifact is flagged as potentially outdated; review it or approve with override")
        if unresolved_high(db, art):
            raise ArtifactError("an unresolved high-severity critique remains; address it or approve with override")
    previous = (db.query(Artifact).filter(Artifact.project_id == art.project_id, Artifact.kind == art.kind,
                                          Artifact.status == "approved", Artifact.id != art.id).all())
    subject = f"{art.kind}.direction"
    ops = [{"op": "add", "subject": subject, "category": "decision", "content": art.title, "authority": "user_confirmed",
            "source_type": "manual", "reason": reason or "Approved", "source_ref": {"artifact_id": art.id}}]
    for item in set_aside or []:
        other = db.get(Artifact, item.get("artifact_id"))
        if other and other.project_id == art.project_id and other.id != art.id:
            ops.append({"op": "add", "subject": subject, "category": "decision", "content": other.title,
                        "status": "rejected", "reason": item.get("reason", ""), "source_ref": {"artifact_id": other.id}})
    kn.commit_patch(db, project, ops, base_revision=kn.current_revision(db, project.id), actor=USER,
                    summary=f"Approved {art.kind}: {art.title}")
    for other_item in set_aside or []:
        other = db.get(Artifact, other_item.get("artifact_id"))
        if other and other.project_id == art.project_id and other.id != art.id and other.status != "superseded":
            other.status, other.decision_reason, other.updated_at = "superseded", other_item.get("reason", ""), _now()
    for old in previous:
        old.status, old.decision_reason, old.updated_at = "superseded", f"Replaced by '{art.title}'", _now()
        _cascade_stale(db, old, f"'{old.title}' was replaced by '{art.title}'")
    art.status, art.decision_reason, art.updated_at = "approved", reason, _now()
    db.commit()
    jobs.emit_event(db, art.project_id, "artifact.approved", {"artifact_id": art.id, "title": art.title})
    return art


# ── dependency awareness ─────────────────────────────────────────────────────

def _flag(art: Artifact, reason: str) -> bool:
    if art.status == "superseded":
        return False
    if art.stale and reason in art.stale_reason:
        return False
    art.stale = True
    art.stale_reason = (art.stale_reason + "\n" if art.stale_reason else "") + reason
    art.updated_at = _now()
    return True


def _cascade_stale(db: Session, source: Artifact, reason: str, seen: set[int] | None = None) -> list[int]:
    seen = seen if seen is not None else {source.id}
    flagged: list[int] = []
    for dep in db.query(ArtifactDependency).filter(ArtifactDependency.depends_on_artifact_id == source.id).all():
        if dep.artifact_id in seen:
            continue
        seen.add(dep.artifact_id)
        child = db.get(Artifact, dep.artifact_id)
        if child and _flag(child, reason):
            flagged.append(child.id)
            flagged += _cascade_stale(db, child, f"'{child.title}' may be outdated", seen)
    return flagged


def mark_affected(db: Session, project_id: int, subjects: set[str], reason: str) -> list[int]:
    """Flag artifacts depending on changed knowledge subjects (and their dependents)."""
    flagged: list[int] = []
    deps = db.query(ArtifactDependency).filter(ArtifactDependency.depends_on_subject.in_(subjects)).all()
    seen: set[int] = set()
    for d in deps:
        art = db.get(Artifact, d.artifact_id)
        if not art or art.project_id != project_id or art.id in seen:
            continue
        seen.add(art.id)
        if _flag(art, f"{reason}: {', '.join(sorted(subjects))}"):
            flagged.append(art.id)
            flagged += _cascade_stale(db, art, f"'{art.title}' may be outdated", seen)
    db.commit()
    if flagged:
        jobs.emit_event(db, project_id, "artifact.stale", {"artifact_ids": flagged, "reason": reason})
    return flagged


def acknowledge(db: Session, art: Artifact) -> Artifact:
    """The user reviewed the flagged artifact and keeps it as is (or has already revised it)."""
    art.stale, art.stale_reason, art.updated_at = False, "", _now()
    db.commit()
    return art


def artifact_out(db: Session, art: Artifact, *, with_sections: bool = True) -> dict[str, Any]:
    out = {"id": art.id, "kind": art.kind, "title": art.title, "status": art.status,
           "direction_group": art.direction_group, "version": art.current_version, "stale": art.stale,
           "stale_reason": art.stale_reason, "decision_reason": art.decision_reason, "created_by": art.created_by,
           "updated_at": art.updated_at.isoformat()}
    if with_sections:
        row = version_row(db, art)
        out["sections"] = sections_of(row)
        out["basis"] = json.loads(row.basis_json or "{}")
        out["critiques"] = [
            {"id": c.id, "version": c.version, "verdict": c.verdict, "status": c.status,
             "issues": [i for i in json.loads(c.issues_json) if i.get("surfaced", True)],
             "missing_evidence": json.loads(c.missing_evidence_json)}
            for c in db.query(ArtifactCritique).filter(ArtifactCritique.artifact_id == art.id, ArtifactCritique.surfaced.is_(True)).all()]
    return out


# ── generation by the Lead Strategist ────────────────────────────────────────

def _json(raw: str) -> dict:
    """Parse model JSON, salvaging complete array items from a truncated reply.

    Live pilot: a reply cut off mid-string made json.loads fail, which silently discarded every response.
    Items that finished before the cut are kept; the unfinished one is dropped.
    """
    s = (raw or "").strip()
    if s.startswith("```"):
        s = s.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    try:
        d = json.loads(s)
        return d if isinstance(d, dict) else {}
    except Exception:
        pass
    out: dict[str, list] = {}
    dec = json.JSONDecoder()
    for m in re.finditer(r'"(\w+)"\s*:\s*\[', s):
        pos, items = m.end(), []
        while pos < len(s):
            while pos < len(s) and s[pos] in " \n\r\t,":
                pos += 1
            if pos >= len(s) or s[pos] == "]":
                break
            try:
                obj, pos = dec.raw_decode(s, pos)
            except ValueError:
                break
            items.append(obj)
        if items:
            out.setdefault(m.group(1), items)
    return out


async def _lead_llm(db: Session, user: User, messages: list[dict], project_id: int, step: str) -> str:
    messages = apply_role_instructions(db, user, "conversation_agent", messages)
    keys = list(ModelRouter(db, user)._get_all_keys().keys())
    over = conversation_override(db, user, "auto", "auto", keys)
    provider, model = over or resolve_role_model(db, user, "conversation_agent", keys)
    # Reconciliation must be quick and bounded: a reasoning model with no budget can think for minutes
    # (live pilot: the critique job never completed within its time budget).
    bounded = step == "critique_reconcile"
    from app.services.llm_retry import with_retry
    return await with_retry(lambda: ModelRouter(db, user).complete(
        provider, model, messages, temperature=0.4 if bounded else 0.6,
        max_tokens=8000, reasoning_effort="low" if bounded else None,
        usage={"project_id": project_id, "agent": "lead_strategist", "workflow_step": step}),
        attempt_sec=LEAD_ATTEMPT_SEC, label=f"lead:{step}")


async def generate_artifacts(db: Session, user: User, project: Project, *, kind: str, instructions: str,
                             direction_group: str = "", count: int = 1) -> list[Artifact]:
    if kind not in KINDS:
        raise ArtifactError(f"unknown artifact kind {kind!r}")
    count = max(1, min(count, 4))
    rejected = [r for r in db.query(KnowledgeRecord).filter(KnowledgeRecord.project_id == project.id,
                                                            KnowledgeRecord.status == "rejected").all()]
    notes = db.query(ResearchNote).filter(ResearchNote.project_id == project.id, ResearchNote.status == "done") \
        .order_by(ResearchNote.id.desc()).limit(3).all()
    base = [a for k in DERIVES_FROM.get(kind, []) for a in db.query(Artifact).filter(
        Artifact.project_id == project.id, Artifact.kind == k, Artifact.status == "approved").all()]
    context = {
        "project_knowledge": kn.context_block(db, project.id),
        "research_evidence": [{"id": n.id, "summary": n.summary[:600]} for n in notes],
        "approved_foundations": [{"kind": a.kind, "title": a.title, "text": to_markdown(a, sections_of(version_row(db, a)))[:2500]} for a in base],
        "rejected_directions_do_not_reuse": [{"content": r.content, "why": r.reason} for r in rejected],
    }
    system = (
        f"You are the Lead Strategist drafting a '{kind}' deliverable. Build ONLY on the supplied project knowledge, "
        "approved foundations and research. Never contradict confirmed decisions; do not reuse rejected directions. "
        f"Produce {count} distinct direction(s) when more than one is requested, each with a rationale, supporting "
        "insight, differentiation and a stated weakness. Return JSON only: {\"directions\": [{\"title\": str, "
        "\"sections\": [{\"title\": str, \"body\": str}]}]}.")
    data = _json(await _lead_llm(db, user, [{"role": "system", "content": system},
                                            {"role": "user", "content": json.dumps({"request": instructions, "context": context}, ensure_ascii=False)}],
                                 project.id, "artifact_generate"))
    out: list[Artifact] = []
    for d in (data.get("directions") or [])[:count]:
        try:
            out.append(create_artifact(db, project, kind, d.get("title") or kind.replace("_", " ").title(),
                                       d.get("sections") or [], actor="lead_strategist",
                                       direction_group=direction_group or (kind if count > 1 else ""),
                                       note="Drafted by Lead Strategist"))
        except ArtifactError as e:
            log.warning("discarded malformed direction: %s", e)
    return out


@handler("artifact.generate")
async def _generate_job(ctx: JobContext) -> dict[str, Any]:
    project = ctx.db.get(Project, ctx.job.project_id)
    if not project or not ctx.user:
        return {"skipped": "missing_project_or_user"}
    p = ctx.payload
    arts = await generate_artifacts(ctx.db, ctx.user, project, kind=p["kind"], instructions=p.get("instructions", ""),
                                    direction_group=p.get("direction_group", ""), count=p.get("count", 1))
    return {"artifact_ids": [a.id for a in arts]}
