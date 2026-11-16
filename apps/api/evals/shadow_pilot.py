"""Shadow-mode pilot on an existing database (use a COPY).

Replays a project's existing user messages through the real Memory Curator in
`shadow` mode: nothing is written to project knowledge. It reports how the
curator's would-be operations compare with the knowledge already known from the
project's brief (imported into the copy as the baseline), plus latency and how
many operations carry a verbatim user quote. Only aggregate numbers are printed;
message and knowledge text is never echoed.

    cp/backup the DB, then:
    DATABASE_URL=sqlite:///path/to/copy.db uv run python -m evals.shadow_pilot --projects 91 1 --limit 25
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from collections import Counter

from app.db.migrations import upgrade_to_head
from app.db.session import SessionLocal, engine
from app.models import ChatMessage, Project, ProviderKey, User
from app.services import knowledge as kn
from app.services import memory_curator as mc
from app.services.agent_roles import save_role_config


async def run(project_ids: list[int], limit: int) -> dict:
    upgrade_to_head(engine)
    out: dict = {"projects": []}
    for pid in project_ids:
        db = SessionLocal()
        try:
            project = db.get(Project, pid)
            user = db.get(User, project.owner_id) if project else None
            if not project or not user:
                out["projects"].append({"project_id": pid, "error": "not found"})
                continue
            has_key = db.query(ProviderKey).filter(ProviderKey.user_id == user.id).count()
            key_from_env = False
            if not has_key and os.environ.get("OPENROUTER_API_KEY"):  # copy only: never the original DB
                from app.core.security import encrypt_secret
                db.add(ProviderKey(user_id=user.id, provider="openrouter", label="pilot", is_default=True, default_model="x",
                                   encrypted_api_key=encrypt_secret(os.environ["OPENROUTER_API_KEY"])))
                db.commit()
                key_from_env, has_key = True, 1
            save_role_config(db, user, "memory_curator", provider="openrouter", model="deepseek/deepseek-v4.1-flash",
                             enabled=True, mode="shadow")
            baseline = kn.backfill_from_brief(db, project)
            live = {(r.subject, r.content.strip().lower()) for r in kn.active_records(db, pid)}
            subjects = {s for s, _ in live}
            rows = (db.query(ChatMessage).filter(ChatMessage.project_id == pid, ChatMessage.role == "user",
                                                 ChatMessage.agent != "brainstorm").order_by(ChatMessage.id.desc()).limit(limit).all())
            rows.reverse()
            verdicts, skipped, latencies, ops_total, quoted, errors = Counter(), 0, [], 0, 0, 0
            subj_count, cat_count, per_msg = Counter(), Counter(), []
            for m in rows:
                t = time.time()
                try:
                    res = await mc.curate(db, user, db.get(Project, pid), message=m.content, message_id=m.id, mode="shadow")
                except Exception as e:  # noqa: BLE001
                    errors += 1
                    continue
                if res.get("skipped"):
                    skipped += 1
                    continue
                latencies.append(round(time.time() - t, 1))
                per_msg.append(len(res.get("ops", [])))
                for op in res.get("ops", []):
                    subj_count[op.get("subject") or f"revise:{op.get('target_id')}"] += 1
                    cat_count[op["category"]] += 1
                    ops_total += 1
                    quoted += op.get("authority") == "user_stated"
                    if op["op"] == "revise":
                        verdicts["revision"] += 1
                    elif (op.get("subject"), op["content"].strip().lower()) in live:
                        verdicts["already_known"] += 1
                    elif op.get("subject") in subjects:
                        verdicts["differs_from_brief"] += 1
                    else:
                        verdicts["new_subject"] += 1
            latencies.sort()
            out["projects"].append({
                "project_id": pid, "messages_replayed": len(rows), "skipped_not_material": skipped, "errors": errors,
                "baseline_records_from_brief": baseline, "ops_proposed": ops_total,
                "ops_with_verbatim_user_quote": quoted, "distinct_subjects": len(subj_count), "top_subjects": subj_count.most_common(8), "categories": dict(cat_count), "ops_per_message_max": max(per_msg) if per_msg else 0, "verdicts": dict(verdicts), "has_provider_key": bool(has_key), "key_from_env": key_from_env,
                "latency_s_median": latencies[len(latencies) // 2] if latencies else None,
                "latency_s_max": latencies[-1] if latencies else None,
                "knowledge_written_in_shadow": db.query(kn.KnowledgeRecord).filter(
                    kn.KnowledgeRecord.project_id == pid, kn.KnowledgeRecord.created_by == "memory_curator").count(),
            })
        finally:
            db.close()
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--projects", type=int, nargs="+", required=True)
    ap.add_argument("--limit", type=int, default=25)
    a = ap.parse_args()
    print(json.dumps(asyncio.run(run(a.projects, a.limit)), indent=2))
