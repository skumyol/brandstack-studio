"""Full-workflow pilot on an existing project, in APPLY mode, on a COPY of the database.

Runs the real pipeline end to end through the real job queue and real models:
curator replay (apply) → project retrieval (real embeddings) → web research →
generated competing directions → critic + Lead reconciliation. Prints aggregates
only (counts, statuses, timings), never message or knowledge text.

    DATABASE_URL=sqlite:///copy.db uv run python -m evals.full_pilot --project 91 --limit 20 \
        --research "How are boutique hotels in <market> positioning?"
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from collections import Counter

from app.core.security import encrypt_secret
from app.db.migrations import upgrade_to_head
from app.db.session import SessionLocal, engine
from app.models import (Artifact, ArtifactCritique, ChatMessage, Job, KnowledgeRecord, Project, ProviderKey, ResearchNote,
                        SearchChunk, User)
from app.services import artifacts as A
from app.services import jobs, knowledge as kn
from app.services import memory_curator as mc
from app.services.agent_roles import save_role_config
from app.services.delegation import TaskSpec, delegate
from app.services.retrieval import hybrid_search, reindex_project

FAST = "deepseek/deepseek-v4.1-flash"


async def run(pid: int, limit: int, research_q: str) -> dict:
    upgrade_to_head(engine)
    import app.services.memory_curator, app.services.source_pipeline, app.services.research, app.services.artifacts, app.services.critic  # noqa: F401
    rep: dict = {"project_id": pid, "stages": {}}
    db = SessionLocal()
    project = db.get(Project, pid)
    user = db.get(User, project.owner_id)
    if not db.query(ProviderKey).filter_by(user_id=user.id).count() and os.environ.get("OPENROUTER_API_KEY"):
        db.add(ProviderKey(user_id=user.id, provider="openrouter", label="pilot", is_default=True, default_model="x",
                           encrypted_api_key=encrypt_secret(os.environ["OPENROUTER_API_KEY"])))
        db.commit()
    for role in ("memory_curator", "source_analyst", "research_analyst", "strategy_critic", "conversation_agent"):
        save_role_config(db, user, role, provider="openrouter", model=FAST, enabled=True, mode="apply")

    # 1. curator in APPLY mode, replayed in order so knowledge accumulates and corrections have something to revise
    t = time.time()
    base = kn.backfill_from_brief(db, project)
    rows = db.query(ChatMessage).filter(ChatMessage.project_id == pid, ChatMessage.role == "user", ChatMessage.agent != "brainstorm") \
        .order_by(ChatMessage.id.desc()).limit(limit).all()[::-1]
    stats, errors = Counter(), 0
    for m in rows:
        try:
            r = await mc.curate(db, user, db.get(Project, pid), message=m.content, message_id=m.id, mode="apply")
        except Exception:  # noqa: BLE001
            errors += 1
            db.rollback()
            continue
        for c in r.get("committed", []):
            stats[c["status"]] += 1
            stats["conflict_parked"] += bool(c.get("conflicts_with_id"))
        stats["revise_ops"] += sum(1 for o in r.get("ops", []) if o["op"] == "revise")
    recs = db.query(KnowledgeRecord).filter(KnowledgeRecord.project_id == pid).all()
    rep["stages"]["curator_apply"] = {
        "messages": len(rows), "errors": errors, "brief_baseline": base, "seconds": round(time.time() - t),
        "records_by_status": dict(Counter(r.status for r in recs)), "by_category_live": dict(Counter(r.category for r in recs if r.status == "accepted")),
        "decisions_auto_accepted": sum(1 for r in recs if r.category == "decision" and r.status == "accepted"),
        "decisions_held_as_proposals": sum(1 for r in recs if r.category == "decision" and r.status == "proposed"),
        "supersession_chains": sum(1 for r in recs if r.supersedes_id), "revision": kn.current_revision(db, pid),
        "conflicts_parked": stats["conflict_parked"], "revise_ops": stats["revise_ops"]}

    # 2. retrieval over everything (real embedding model)
    t = time.time()
    idx = await reindex_project(db, user, pid)
    models = Counter(c.embed_model for c in db.query(SearchChunk).filter(SearchChunk.project_id == pid))
    hits = await hybrid_search(db, user, pid, "what is the positioning and who is the audience", k=5)
    rep["stages"]["retrieval"] = {"indexed": idx, "embed_models": dict(models), "top_hits_collections": [h["collection"] for h in hits],
                                  "seconds": round(time.time() - t)}

    # 3. research through the queue (user-requested: no approval gate)
    t = time.time()
    jobs.SessionFactory = SessionLocal
    delegate(db, project, TaskSpec(kind="research", objective=research_q, initiated_by="user"), user_id=user.id)
    await jobs.run_pending()
    note = SessionLocal().query(ResearchNote).filter_by(project_id=pid).order_by(ResearchNote.id.desc()).first()
    f, s_, u = (json.loads(x) for x in (note.findings_json, note.sources_json, note.unsupported_json))
    rep["stages"]["research"] = {"status": note.status, "findings": len(f), "sources": len(s_), "unsupported": len(u),
                                 "all_findings_cited": all(x["source_ids"] for x in f), "seconds": round(time.time() - t),
                                 "evidence_types": dict(Counter(x["evidence_type"] for x in s_))}

    # 4. generate competing directions through the queue
    t = time.time()
    jobs.enqueue(db, pid, "artifact.generate", {"kind": "positioning", "instructions": "Two distinct positioning directions grounded in what we know",
                                                "count": 2}, user_id=user.id, timeout_sec=300)
    await jobs.run_pending()
    db2 = SessionLocal()
    arts = db2.query(Artifact).filter_by(project_id=pid).all()
    rep["stages"]["generate"] = {"directions": len(arts), "statuses": dict(Counter(a.status for a in arts)),
                                 "authors": dict(Counter(a.created_by for a in arts)), "seconds": round(time.time() - t)}

    # 5. critic + Lead reconciliation through the queue, then approve one and flag dependents
    t = time.time()
    if arts:
        target = arts[0]
        A.transition(db2, target, "internal_review", actor="user", user_id=user.id)
        await jobs.run_pending()
        db3 = SessionLocal()
        target = db3.get(Artifact, target.id)
        crits = db3.query(ArtifactCritique).filter_by(artifact_id=target.id).all()
        issues = [i for c in crits for i in json.loads(c.issues_json)]
        rep["stages"]["critique"] = {
            "status_after": target.status, "versions": target.current_version, "critiques": len(crits),
            "issues_by_severity": dict(Counter(i["severity"] for i in issues)),
            "issues_by_dimension": dict(Counter(i["dimension"] for i in issues)),
            "stances": dict(Counter(i.get("stance", "none") for i in issues)),
            "surfaced_to_user": sum(1 for c in crits if c.surfaced), "seconds": round(time.time() - t)}
        # 6. approval records the decision + rejected alternative as knowledge, flags nothing it should not
        if target.status == "user_review" and len(arts) > 1:
            other = arts[1]
            proj = db3.get(Project, pid)
            A.approve(db3, proj, target, reason="pilot", set_aside=[{"artifact_id": other.id, "reason": "pilot"}], override=True)
            live = kn.active_records(db3, pid, "positioning.direction")
            rep["stages"]["approve"] = {"decision_live": len(live), "authority": live[0].authority if live else None,
                                        "rejected_alternatives": db3.query(KnowledgeRecord).filter_by(project_id=pid, status="rejected").count()}
        db3.close()
    j = SessionLocal()
    rep["jobs"] = dict(Counter(x.status for x in j.query(Job).filter_by(project_id=pid)))
    rep["job_errors"] = [(x.kind, (x.error or "")[:80]) for x in j.query(Job).filter_by(project_id=pid) if x.status in {"dead", "queued", "running"}]
    from app.models import ProjectEvent
    rep["events"] = dict(Counter(e.type for e in j.query(ProjectEvent).filter_by(project_id=pid)))
    return rep


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", type=int, required=True)
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--research", required=True)
    a = ap.parse_args()
    print(json.dumps(asyncio.run(run(a.project, a.limit, a.research)), indent=2, default=str))
