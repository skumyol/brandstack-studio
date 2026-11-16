"""Project knowledge: canonical, revisioned, provenance-aware memory.

Rules enforced here (not in prompts):
- Records are never deleted; revisions supersede and the chain stays readable.
- Every commit is made against a project revision. A stale base is refused so
  a slow background worker can never overwrite newer decisions.
- A user-confirmed record is never replaced by inference. A conflicting
  change from anything but the user, or an unconfirmed one, is stored as a
  proposal linked to the record it conflicts with, to be asked about in chat.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import BriefVersion, KnowledgeRecord, Project, ProjectBrief, ProjectRevision

CATEGORIES = {"fact", "constraint", "hypothesis", "proposal", "decision", "preference"}
STATUSES = {"proposed", "accepted", "rejected", "superseded"}
AUTHORITIES = ("inferred", "source_supported", "user_stated", "user_confirmed")  # ascending
# One live value per subject for these categories; others may coexist.
SINGLE_VALUED = {"fact", "decision"}
USER_ACTORS = {"user"}


class StaleRevision(Exception):
    def __init__(self, base: int, current: int):
        super().__init__(f"Project moved from revision {base} to {current}")
        self.base, self.current = base, current


class KnowledgeError(ValueError):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def current_revision(db: Session, project_id: int) -> int:
    row = (
        db.query(ProjectRevision)
        .filter(ProjectRevision.project_id == project_id)
        .order_by(ProjectRevision.revision.desc())
        .first()
    )
    return row.revision if row else 0


def active_records(db: Session, project_id: int, subject: str | None = None) -> list[KnowledgeRecord]:
    q = db.query(KnowledgeRecord).filter(KnowledgeRecord.project_id == project_id, KnowledgeRecord.status == "accepted")
    if subject:
        q = q.filter(KnowledgeRecord.subject == subject)
    return q.order_by(KnowledgeRecord.subject, KnowledgeRecord.id).all()


def pending_proposals(db: Session, project_id: int) -> list[KnowledgeRecord]:
    return (
        db.query(KnowledgeRecord)
        .filter(KnowledgeRecord.project_id == project_id, KnowledgeRecord.status == "proposed")
        .order_by(KnowledgeRecord.id)
        .all()
    )


def history(db: Session, record_id: int) -> list[KnowledgeRecord]:
    """The chain of records leading to `record_id`, oldest first."""
    chain: list[KnowledgeRecord] = []
    seen: set[int] = set()
    rec = db.get(KnowledgeRecord, record_id)
    while rec and rec.id not in seen:
        seen.add(rec.id)
        chain.append(rec)
        rec = db.get(KnowledgeRecord, rec.supersedes_id) if rec.supersedes_id else None
    return list(reversed(chain))


def _rank(authority: str) -> int:
    return AUTHORITIES.index(authority) if authority in AUTHORITIES else 0


def _default_authority(actor: str, source_type: str) -> str:
    if actor in USER_ACTORS and source_type in {"user_message", "manual", "brief_import"}:
        return "user_stated"
    if source_type in {"document", "research"}:
        return "source_supported"
    return "inferred"


def _apply_add(db: Session, project: Project, op: dict[str, Any], actor: str, rev: int) -> KnowledgeRecord:
    subject = (op.get("subject") or "").strip()
    content = (op.get("content") or "").strip()
    category = op.get("category", "fact")
    if not subject or not content:
        raise KnowledgeError("add requires subject and content")
    if category not in CATEGORIES:
        raise KnowledgeError(f"unknown category {category!r}")
    source_type = op.get("source_type", "manual")
    authority = op.get("authority") or _default_authority(actor, source_type)
    if authority not in AUTHORITIES:
        raise KnowledgeError(f"unknown authority {authority!r}")
    # Only the user can mint user_confirmed.
    if authority == "user_confirmed" and actor not in USER_ACTORS:
        authority = "user_stated" if source_type == "user_message" else "inferred"

    rec = KnowledgeRecord(
        project_id=project.id, subject=subject, content=content, category=category,
        source_type=source_type, source_ref=json.dumps(op.get("source_ref") or {}),
        authority=authority, verified=bool(op.get("verified", False)),
        reason=op.get("reason", ""), created_by=actor, revision=rev,
        created_at=_now(), updated_at=_now(),
    )
    # Agents propose unless the evidence is the user's own words or a cited source.
    wants_accept = op.get("status") == "accepted" or authority in {"user_stated", "user_confirmed"}
    if op.get("status") == "proposed":  # caller explicitly holds this for confirmation
        wants_accept = False
    rec.status = "accepted" if wants_accept else "proposed"
    if op.get("status") == "rejected" and actor in USER_ACTORS:
        # A recorded rejected alternative: kept for the "why not" memory, never live.
        rec.status = "rejected"
        db.add(rec)
        db.flush()
        return rec

    existing = None
    if category in SINGLE_VALUED:
        existing = (
            db.query(KnowledgeRecord)
            .filter(KnowledgeRecord.project_id == project.id, KnowledgeRecord.subject == subject,
                    KnowledgeRecord.category == category, KnowledgeRecord.status == "accepted")
            .order_by(KnowledgeRecord.id.desc()).first()
        )
    if existing and existing.content.strip() != content:
        protected = existing.authority == "user_confirmed" and rec.authority != "user_confirmed"
        weaker = _rank(rec.authority) < _rank(existing.authority)
        # Equal-authority evidence from documents/research is order-dependent (whichever section was read last),
        # so it cannot silently replace an existing value: a person picks. (Real 239-page document: 14 such flips.)
        evidence_clash = rec.authority == "source_supported" and _rank(rec.authority) == _rank(existing.authority)
        if protected or weaker or evidence_clash or rec.status != "accepted":
            # Do not silently replace: park as a proposal linked to the conflict.
            rec.status = "proposed"
            rec.conflicts_with_id = existing.id
        else:
            existing.status = "superseded"
            existing.updated_at = _now()
            rec.supersedes_id = existing.id
            if not rec.reason:
                rec.reason = "Revised by newer instruction"
    elif existing and existing.content.strip() == content:
        return existing  # no-op: idempotent re-statement
    db.add(rec)
    db.flush()
    return rec


def _apply_revise(db: Session, project: Project, op: dict[str, Any], actor: str, rev: int) -> KnowledgeRecord:
    """Replace a specific record (any category) with a new value, keeping history."""
    target = db.get(KnowledgeRecord, op.get("target_id"))
    if not target or target.project_id != project.id or target.status != "accepted":
        raise KnowledgeError("revise target must be an accepted record in this project")
    content = (op.get("content") or "").strip()
    if not content:
        raise KnowledgeError("revise requires content")
    if content == target.content.strip():
        return target
    source_type = op.get("source_type", "manual")
    authority = op.get("authority") or _default_authority(actor, source_type)
    if authority == "user_confirmed" and actor not in USER_ACTORS:
        authority = "user_stated" if source_type == "user_message" else "inferred"
    rec = KnowledgeRecord(
        project_id=project.id, subject=target.subject, content=content, category=target.category,
        source_type=source_type, source_ref=json.dumps(op.get("source_ref") or {}),
        authority=authority, reason=op.get("reason", "") or "Revised", created_by=actor, revision=rev,
        created_at=_now(), updated_at=_now(),
    )
    accepted_ok = authority in {"user_stated", "user_confirmed"} and op.get("status") != "proposed" and not (
        target.authority == "user_confirmed" and authority != "user_confirmed"
    )
    if accepted_ok and _rank(authority) >= _rank(target.authority) - 1:
        rec.status = "accepted"
        rec.supersedes_id = target.id
        target.status = "superseded"
        target.updated_at = _now()
    else:
        rec.status = "proposed"
        rec.conflicts_with_id = target.id
    db.add(rec)
    db.flush()
    return rec


def _apply_decide(db: Session, project: Project, op: dict[str, Any], actor: str, rev: int) -> KnowledgeRecord:
    """accept / reject a proposal. Accepting a conflicting proposal supersedes its target."""
    if actor not in USER_ACTORS:
        raise KnowledgeError("only the user can accept or reject proposals")
    rec = db.get(KnowledgeRecord, op.get("target_id"))
    if not rec or rec.project_id != project.id:
        raise KnowledgeError("unknown record")
    if op["op"] == "reject":
        rec.status = "rejected"
        rec.reason = op.get("reason", rec.reason)
    else:
        if rec.status != "accepted":
            current = db.get(KnowledgeRecord, rec.conflicts_with_id) if rec.conflicts_with_id else None
            if rec.category in SINGLE_VALUED:
                # The recorded conflict target may already be superseded (e.g. a
                # competing proposal was accepted first). Whatever record holds
                # this single-valued slot now is the one being replaced.
                current = (
                    db.query(KnowledgeRecord)
                    .filter(KnowledgeRecord.project_id == project.id,
                            KnowledgeRecord.subject == rec.subject,
                            KnowledgeRecord.category == rec.category,
                            KnowledgeRecord.status == "accepted",
                            KnowledgeRecord.id != rec.id)
                    .order_by(KnowledgeRecord.id.desc()).first()
                )
            if current and current.status == "accepted":
                current.status = "superseded"
                current.updated_at = _now()
                rec.supersedes_id = current.id
            rec.conflicts_with_id = None
        rec.status = "accepted"
        rec.authority = "user_confirmed"
        if op.get("reason"):
            rec.reason = op["reason"]
    rec.updated_at = _now()
    db.flush()  # subsequent operations in this patch must see this decision
    return rec


def commit_patch(
    db: Session, project: Project, ops: list[dict[str, Any]], *,
    base_revision: int, actor: str = "user", summary: str = "",
) -> dict[str, Any]:
    """Validate and commit a patch atomically against `base_revision`."""
    cur = current_revision(db, project.id)
    if base_revision != cur:
        raise StaleRevision(base_revision, cur)
    if not ops:
        return {"revision": cur, "records": []}
    rev = cur + 1
    # Reserve exactly the checked revision before touching records. The unique
    # (project_id, revision) constraint serializes competing commits, including
    # the first commit to a project; a loser rolls back without applying its ops.
    reservation = ProjectRevision(project_id=project.id, revision=rev, actor=actor,
                                  summary=summary or f"{len(ops)} knowledge change(s)", created_at=_now())
    db.add(reservation)
    try:
        db.flush([reservation])
    except IntegrityError:
        db.rollback()
        raise StaleRevision(base_revision, current_revision(db, project.id))
    results: list[KnowledgeRecord] = []
    try:
        for op in ops:
            kind = op.get("op")
            if kind == "add":
                results.append(_apply_add(db, project, op, actor, rev))
            elif kind == "revise":
                results.append(_apply_revise(db, project, op, actor, rev))
            elif kind in {"accept", "reject"}:
                results.append(_apply_decide(db, project, op, actor, rev))
            else:
                raise KnowledgeError(f"unknown op {kind!r}")
        project.updated_at = _now()
        db.flush()  # autoflush is off: make the new record states visible to sync_brief
        sync_brief(db, project)
        db.commit()
    except Exception:
        db.rollback()
        raise
    for r in results:
        db.refresh(r)
    _flag_affected_artifacts(db, project, results)
    return {"revision": rev, "records": results}


def _flag_affected_artifacts(db: Session, project: Project, results: list[KnowledgeRecord]) -> None:
    """Live knowledge changed: flag dependent artifacts as potentially outdated (never rewrite them)."""
    changed = {r.subject for r in results if r.status == "accepted" and (r.supersedes_id or r.revision)}
    changed |= {db.get(KnowledgeRecord, r.supersedes_id).subject for r in results if r.supersedes_id}
    if not changed:
        return
    try:
        from app.services.artifacts import mark_affected
        mark_affected(db, project.id, changed, "A project decision or constraint changed")
    except Exception:  # noqa: BLE001 - flagging must never fail a knowledge commit
        import logging
        logging.getLogger("brandstack").exception("artifact impact flagging failed")


# ── Brief as a view ───────────────────────────────────────────────────────────

def knowledge_fields(db: Session, project_id: int) -> dict[str, str]:
    """Live single-valued content per subject, for brief rendering."""
    fields: dict[str, str] = {}
    for r in active_records(db, project_id):
        if r.category in SINGLE_VALUED or r.subject not in fields:
            fields[r.subject] = r.content
    return fields


KNOWLEDGE_START = "<!-- knowledge:start -->"
KNOWLEDGE_END = "<!-- knowledge:end -->"


def _merge_markdown(existing_md: str, existing_fields: dict, merged_fields: dict, project_type: str) -> str:
    """Never replace hand-written brief text.

    - empty brief, or one that is just the generated rendering of its fields: regenerate it fully;
    - otherwise the generated rendering lives only between KNOWLEDGE_START/END markers and is replaced in
      place (or appended once), so free-form prose written by a person is preserved byte for byte.
    (Real-project apply run: a 1,634-character prose brief had been overwritten by a field rendering.)
    """
    from app.services.prompts import brief_fields_to_markdown
    generated = brief_fields_to_markdown(merged_fields, project_type)
    md = existing_md or ""
    if not md.strip() or md.strip() == brief_fields_to_markdown(existing_fields, project_type).strip():
        return generated
    block = f"{KNOWLEDGE_START}\n{generated}\n{KNOWLEDGE_END}"
    if KNOWLEDGE_START in md and KNOWLEDGE_END in md:
        head, _, rest = md.partition(KNOWLEDGE_START)
        _, _, tail = rest.partition(KNOWLEDGE_END)
        return f"{head}{block}{tail}"
    return f"{md.rstrip()}\n\n{block}\n"


def sync_brief(db: Session, project: Project) -> bool:
    """Regenerate brief fields from accepted knowledge (knowledge wins per key) without losing hand-written text."""
    from app.services.prompts import get_brief_fields

    known = {k for s in get_brief_fields(project.project_type) for k in (f["key"] for f in s["fields"])}
    derived = {k: v for k, v in knowledge_fields(db, project.id).items() if k in known}
    if not derived:
        return False
    brief = project.brief or ProjectBrief(project_id=project.id, content_markdown="", content_json="{}", version=0)
    try:
        existing = json.loads(brief.content_json or "{}").get("fields", {})
    except Exception:
        existing = {}
    merged = {**existing, **derived}
    if merged == existing:
        return False
    if brief.id and brief.content_markdown:
        db.add(BriefVersion(
            brief_id=brief.id, project_id=project.id, version=brief.version,
            content_markdown=brief.content_markdown, content_json=brief.content_json, source="knowledge",
        ))
    brief.content_json = json.dumps({"fields": merged})
    brief.content_markdown = _merge_markdown(brief.content_markdown, existing, merged, project.project_type)
    brief.version = (brief.version or 0) + 1
    brief.updated_at = _now()
    db.add(brief)
    return True


def backfill_from_brief(db: Session, project: Project) -> int:
    """Import legacy brief fields as user-stated knowledge. Idempotent."""
    if not project.brief:
        return 0
    try:
        fields = json.loads(project.brief.content_json or "{}").get("fields", {})
    except Exception:
        return 0
    ops = []
    for key, value in fields.items():
        if isinstance(value, str) and value.strip() and not active_records(db, project.id, key):
            ops.append({"op": "add", "subject": key, "content": value, "category": "fact",
                        "source_type": "brief_import", "status": "accepted"})
    if not ops:
        return 0
    out = commit_patch(db, project, ops, base_revision=current_revision(db, project.id),
                       actor="user", summary="Imported legacy brief")
    return len(out["records"])


def context_block(db: Session, project_id: int, max_chars: int = 6000) -> str:
    """Confirmed knowledge for direct injection into the Lead Strategist context."""
    order = {"decision": 0, "constraint": 1, "fact": 2, "preference": 3, "hypothesis": 4, "proposal": 5}
    recs = sorted(active_records(db, project_id), key=lambda r: (order.get(r.category, 9), r.subject, r.id))
    lines, used = [], 0
    for r in recs:
        tag = "CONFIRMED" if r.authority == "user_confirmed" else ("STATED" if r.authority == "user_stated" else r.authority.upper())
        line = f"- [{r.category.upper()}/{tag}] {r.subject}: {r.content}"
        if used + len(line) > max_chars:
            break
        lines.append(line)
        used += len(line)
    pend = pending_proposals(db, project_id)
    if pend:
        lines.append("OPEN (unconfirmed — ask the user, do not treat as settled):")
        for r in pend[:10]:
            lines.append(f"- {r.subject}: {r.content}" + (f" (conflicts with record #{r.conflicts_with_id})" if r.conflicts_with_id else ""))
    return "\n".join(lines)
