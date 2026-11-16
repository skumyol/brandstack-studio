"""Durable jobs, Memory Curator validation, role settings, event replay."""
import asyncio
import json

import pytest

from app.models import Job, KnowledgeRecord, Project, User
from app.services import jobs, knowledge as kn, memory_curator as mc


def _pid(client, auth_headers, name="P"):
    return client.post("/projects", json={"name": name, "project_type": "hotel"}, headers=auth_headers).json()["id"]


def _user(db_session):
    return db_session.query(User).first()


# ── jobs ─────────────────────────────────────────────────────────────────────

def test_enqueue_is_idempotent(client, auth_headers, db_session):
    pid = _pid(client, auth_headers)
    a = jobs.enqueue(db_session, pid, "memory.curate", {"message": "x"}, key="k1")
    b = jobs.enqueue(db_session, pid, "memory.curate", {"message": "x"}, key="k1")
    assert a.id == b.id
    assert db_session.query(Job).count() == 1


def test_unknown_kind_rejected(client, auth_headers, db_session):
    pid = _pid(client, auth_headers)
    with pytest.raises(ValueError):
        jobs.enqueue(db_session, pid, "do.anything")


async def test_success_persists_result_then_emits_event(client, auth_headers, db_session):
    pid = _pid(client, auth_headers)

    @jobs.handler("critique.run")
    async def ok(ctx):
        return {"hello": "world"}

    j = jobs.enqueue(db_session, pid, "critique.run", user_id=_user(db_session).id)
    assert await jobs.run_pending() == 1
    db_session.expire_all()
    j = db_session.get(Job, j.id)
    assert j.status == "succeeded" and json.loads(j.result) == {"hello": "world"}
    ev = client.get(f"/projects/{pid}/agent-events", headers=auth_headers).json()
    assert [e["type"] for e in ev["events"]] == ["critique.run.done"]
    # replay after last id yields nothing new
    assert client.get(f"/projects/{pid}/agent-events?after={ev['last_id']}", headers=auth_headers).json()["events"] == []


async def test_retry_with_backoff_then_dead_letter(client, auth_headers, db_session):
    pid = _pid(client, auth_headers)
    calls = {"n": 0}

    @jobs.handler("research.run")
    async def boom(ctx):
        calls["n"] += 1
        raise RuntimeError("provider down")

    j = jobs.enqueue(db_session, pid, "research.run", max_attempts=2)
    await jobs.run_pending()
    db_session.expire_all()
    j = db_session.get(Job, j.id)
    assert j.status == "queued" and j.attempts == 1 and "provider down" in j.error
    j.run_after = jobs._now()  # skip the backoff wait
    db_session.commit()
    await jobs.run_pending()
    db_session.expire_all()
    j = db_session.get(Job, j.id)
    assert j.status == "dead" and calls["n"] == 2
    types = [e["type"] for e in client.get(f"/projects/{pid}/agent-events", headers=auth_headers).json()["events"]]
    assert "research.run.failed" in types


async def test_timeout_counts_as_failure(client, auth_headers, db_session):
    pid = _pid(client, auth_headers)

    @jobs.handler("source.process")
    async def slow(ctx):
        await asyncio.sleep(5)

    j = jobs.enqueue(db_session, pid, "source.process", max_attempts=1, timeout_sec=0.05)
    await jobs.run_pending()
    db_session.expire_all()
    j = db_session.get(Job, j.id)
    assert j.status == "dead" and "timed out" in j.error


async def test_one_running_job_per_project(client, auth_headers, db_session):
    pid = _pid(client, auth_headers)
    a = jobs.enqueue(db_session, pid, "critique.run")
    b = jobs.enqueue(db_session, pid, "research.run")
    first = jobs.claim_next(db_session)
    assert first.id == a.id
    assert jobs.claim_next(db_session) is None  # project busy
    first.status = "succeeded"
    db_session.commit()
    assert jobs.claim_next(db_session).id == b.id


def test_stale_running_job_is_reclaimed(client, auth_headers, db_session):
    from datetime import timedelta
    pid = _pid(client, auth_headers)
    j = jobs.enqueue(db_session, pid, "critique.run", timeout_sec=1)
    jobs.claim_next(db_session)
    db_session.refresh(j)
    j.locked_at = jobs._now() - timedelta(minutes=5)
    db_session.commit()
    again = jobs.claim_next(db_session)
    assert again.id == j.id and again.attempts == 2


def test_supersede_and_cancel(client, auth_headers, db_session):
    pid = _pid(client, auth_headers)
    old = jobs.enqueue(db_session, pid, "critique.run", key="a")
    jobs.enqueue(db_session, pid, "critique.run", key="b", supersede_queued=True)
    db_session.refresh(old)
    assert old.status == "superseded"
    newest = db_session.query(Job).filter(Job.idempotency_key == "b").one()
    r = client.post(f"/projects/{pid}/jobs/{newest.id}/cancel", headers=auth_headers)
    assert r.json() == {"cancelled": True}


async def test_stale_revision_retries_promptly(client, auth_headers, db_session):
    pid = _pid(client, auth_headers)
    state = {"n": 0}

    @jobs.handler("artifact.impact_scan")
    async def stale(ctx):
        state["n"] += 1
        if state["n"] == 1:
            raise kn.StaleRevision(0, 1)
        return {"ok": True}

    jobs.enqueue(db_session, pid, "artifact.impact_scan")
    await jobs.run_pending()
    assert state["n"] == 2  # retried immediately (no backoff)


def test_hourly_budget(client, auth_headers, db_session, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "jobs_max_per_project_hour", 2)
    pid = _pid(client, auth_headers)
    assert jobs.enqueue(db_session, pid, "critique.run", key="1")
    assert jobs.enqueue(db_session, pid, "critique.run", key="2")
    assert jobs.enqueue(db_session, pid, "critique.run", key="3") is None


# ── curator ──────────────────────────────────────────────────────────────────

def test_is_material_gate():
    assert not mc.is_material("thanks!")
    assert not mc.is_material("ok")
    assert mc.is_material("The hotel has 180 guestrooms and targets younger locals.")


def test_validation_assigns_authority_deterministically(client, auth_headers, db_session):
    pid = _pid(client, auth_headers)
    msg = "The hotel has 180 guestrooms. I think locals might like a social concept."
    ops = mc.validate_ops([
        {"op": "add", "subject": "Room Count", "category": "fact", "content": "180 guestrooms", "quote": "The hotel has 180 guestrooms"},
        {"op": "add", "subject": "audience", "category": "hypothesis", "content": "Locals like social", "quote": "they will love a social bar"},
        {"op": "revise", "target_id": 999, "content": "nope", "quote": "x"},
        {"op": "add", "subject": "", "content": "no subject"},
        {"op": "delete", "subject": "x", "content": "x"},
    ], msg, db_session, pid, 7)
    assert len(ops) == 2
    assert ops[0]["authority"] == "user_stated" and ops[0]["status"] == "accepted" and ops[0]["subject"] == "room_count"
    assert ops[1]["authority"] == "inferred" and ops[1]["status"] == "proposed"  # fabricated quote rejected


async def _run_curator(db_session, project, message, raw, monkeypatch, mode="apply"):
    async def fake(db, user, messages, usage):
        return json.dumps(raw)
    monkeypatch.setattr(mc, "_complete", fake)
    return await mc.curate(db_session, _user(db_session), project, message=message, mode=mode)


async def test_correction_revises_and_keeps_history(client, auth_headers, db_session, monkeypatch):
    pid = _pid(client, auth_headers)
    project = db_session.get(Project, pid)
    m1 = "The brand should feel youthful and playful in tone."
    r1 = await _run_curator(db_session, project, m1, {"ops": [
        {"op": "add", "subject": "tone", "category": "preference", "content": "Youthful and playful",
         "quote": "youthful and playful"}]}, monkeypatch)
    first_id = r1["committed"][0]["id"]
    m2 = "Actually the client thinks playful is too casual; we want sophisticated but unconventional."
    r2 = await _run_curator(db_session, project, m2, {"ops": [
        {"op": "revise", "target_id": first_id, "content": "Sophisticated but unconventional",
         "quote": "we want sophisticated but unconventional", "reason": "Client found playful too casual"}]}, monkeypatch)
    new_id = r2["committed"][0]["id"]
    assert r2["committed"][0]["status"] == "accepted"
    live = [r.content for r in kn.active_records(db_session, pid, "tone")]
    assert live == ["Sophisticated but unconventional"]
    chain = kn.history(db_session, new_id)
    assert [r.status for r in chain] == ["superseded", "accepted"]
    assert chain[1].reason == "Client found playful too casual"


async def test_curator_never_overrides_confirmed_decision(client, auth_headers, db_session, monkeypatch):
    pid = _pid(client, auth_headers)
    project = db_session.get(Project, pid)
    kn.commit_patch(db_session, project, [{"op": "add", "subject": "positioning", "category": "decision",
                                           "content": "Territory B", "authority": "user_confirmed"}],
                    base_revision=0, actor="user")
    msg = "Maybe we should consider territory A instead, what do you think?"
    out = await _run_curator(db_session, project, msg, {"ops": [
        {"op": "add", "subject": "positioning", "category": "decision", "content": "Territory A", "quote": "consider territory A instead"}
    ]}, monkeypatch)
    assert out["committed"][0]["status"] == "proposed" and out["committed"][0]["conflicts_with_id"]
    assert [r.content for r in kn.active_records(db_session, pid, "positioning")] == ["Territory B"]


async def test_shadow_mode_does_not_mutate(client, auth_headers, db_session, monkeypatch):
    pid = _pid(client, auth_headers)
    project = db_session.get(Project, pid)
    out = await _run_curator(db_session, project, "We are targeting young local professionals in Lisbon.",
                             {"ops": [{"op": "add", "subject": "audience", "category": "fact",
                                       "content": "Young local professionals", "quote": "young local professionals"}]},
                             monkeypatch, mode="shadow")
    assert out["mode"] == "shadow" and len(out["ops"]) == 1 and out["committed"] == []
    assert db_session.query(KnowledgeRecord).count() == 0


async def test_malformed_llm_output_is_a_noop(client, auth_headers, db_session, monkeypatch):
    pid = _pid(client, auth_headers)
    project = db_session.get(Project, pid)

    async def junk(db, user, messages, usage):
        return "I think the answer is: sure!"
    monkeypatch.setattr(mc, "_complete", junk)
    out = await mc.curate(db_session, _user(db_session), project, message="The hotel opens in 2027 near the harbour.", mode="apply")
    assert out["ops"] == []


async def test_curate_job_end_to_end(client, auth_headers, db_session, monkeypatch):
    pid = _pid(client, auth_headers)

    async def fake(db, user, messages, usage):
        return json.dumps({"ops": [{"op": "add", "subject": "market", "category": "fact",
                                    "content": "Lisbon", "quote": "hotel in Lisbon"}]})
    monkeypatch.setattr(mc, "_complete", fake)
    from app.services.agent_roles import save_role_config
    save_role_config(db_session, _user(db_session), "memory_curator", provider="mock", model="m",
                     enabled=True, mode="apply")
    jobs.enqueue(db_session, pid, "memory.curate", {"message": "We are building a hotel in Lisbon next year.", "message_id": 1},
                 user_id=_user(db_session).id, key="curate:1")
    await jobs.run_pending()
    assert [r.content for r in kn.active_records(db_session, pid, "market")] == ["Lisbon"]
    evs = client.get(f"/projects/{pid}/agent-events", headers=auth_headers).json()["events"]
    assert evs[0]["type"] == "memory.curate.done"


# ── settings & hook ──────────────────────────────────────────────────────────

def test_agent_settings_roundtrip(client, auth_headers):
    roles = client.get("/agent-settings", headers=auth_headers).json()["roles"]
    by = {r["role"]: r for r in roles}
    assert set(by) >= {"conversation_agent", "memory_curator", "source_analyst", "research_analyst", "strategy_critic", "embedding"}
    assert by["embedding"]["model"] == "qwen/qwen3-embedding-8b" and by["memory_curator"]["mode"] == "shadow"
    r = client.put("/agent-settings/conversation_agent", json={"provider": "openrouter", "model": "moonshotai/kimi-k3.1-pro",
                                                                "enabled": True, "mode": "apply"}, headers=auth_headers)
    assert r.status_code == 200
    assert {x["role"]: x for x in client.get("/agent-settings", headers=auth_headers).json()["roles"]}["conversation_agent"]["model"] == "moonshotai/kimi-k3.1-pro"
    assert client.put("/agent-settings/memory_curator", json={"mode": "bogus"}, headers=auth_headers).status_code == 422
    assert client.put("/agent-settings/nope", json={}, headers=auth_headers).status_code == 404
    client.delete("/agent-settings/conversation_agent", headers=auth_headers)
    assert {x["role"]: x for x in client.get("/agent-settings", headers=auth_headers).json()["roles"]}["conversation_agent"]["model"] == "auto"


def test_role_without_key_falls_back_to_mock(client, auth_headers, db_session):
    from app.services.agent_roles import resolve_role_model
    assert resolve_role_model(db_session, _user(db_session), "memory_curator", []) == ("mock", "mock-model")


def test_jobs_are_project_scoped(client, auth_headers, db_session):
    pid = _pid(client, auth_headers)
    assert client.get(f"/projects/{pid}/jobs", headers=auth_headers).status_code == 200
    assert client.get("/projects/9999/jobs", headers=auth_headers).status_code == 404


def test_decisions_from_chat_are_held_for_confirmation(client, auth_headers, db_session):
    """Real-project shadow pilot finding: a third of the ops were decisions auto-accepted from casual chat."""
    pid = _pid(client, auth_headers)
    project = db_session.get(Project, pid)
    msg = "Let's go with the harbour-house territory for the positioning."
    ops = mc.validate_ops([
        {"op": "add", "subject": "positioning", "category": "decision", "content": "Harbour-house territory", "quote": "go with the harbour-house territory"},
        {"op": "add", "subject": "tone", "category": "preference", "content": "Warm", "quote": "Let's go with the harbour-house"}],
        msg, db_session, pid, 1)
    assert [(o["category"], o["status"], o["authority"]) for o in ops] == [("decision", "proposed", "user_stated"), ("preference", "accepted", "user_stated")]
    out = kn.commit_patch(db_session, project, ops, base_revision=0, actor="memory_curator")
    by = {r.subject: r for r in out["records"]}
    assert by["positioning"].status == "proposed" and by["tone"].status == "accepted"
    assert kn.active_records(db_session, pid, "positioning") == []  # not settled until the user confirms in chat
    # revising an existing decision is held too, and keeps the old one live
    kn.commit_patch(db_session, project, [{"op": "add", "subject": "name", "category": "decision", "content": "Harbour House", "authority": "user_confirmed"}],
                    base_revision=kn.current_revision(db_session, pid))
    live = kn.active_records(db_session, pid, "name")[0]
    ops = mc.validate_ops([{"op": "revise", "target_id": live.id, "content": "Harbour Hall", "quote": "rename it Harbour Hall"}],
                          "Maybe rename it Harbour Hall instead.", db_session, pid, 2)
    assert ops[0]["status"] == "proposed"
    r = kn.commit_patch(db_session, project, ops, base_revision=kn.current_revision(db_session, pid), actor="memory_curator")["records"][0]
    assert r.status == "proposed" and r.conflicts_with_id == live.id
    assert [x.content for x in kn.active_records(db_session, pid, "name")] == ["Harbour House"]


def test_revision_needs_an_explicit_correction_cue_to_apply_automatically(client, auth_headers, db_session):
    """Real-project pilot: identical messages gave 0 revisions in one run and 14 in another."""
    pid = _pid(client, auth_headers)
    project = db_session.get(Project, pid)
    kn.commit_patch(db_session, project, [{"op": "add", "subject": "tone", "category": "preference", "content": "Warm and social"}], base_revision=0)
    live = kn.active_records(db_session, pid, "tone")[0]
    assert mc.has_correction_cue("Actually the client wants it more formal.")
    assert not mc.has_correction_cue("We should also think about a rooftop bar and the lobby lighting.")
    marked = mc.validate_ops([{"op": "revise", "target_id": live.id, "content": "Formal", "quote": "client wants it more formal"}],
                             "Actually the client wants it more formal.", db_session, pid, 1)
    assert marked[0]["status"] == "accepted"  # explicit correction: applies and supersedes, history kept
    unmarked = mc.validate_ops([{"op": "revise", "target_id": live.id, "content": "Quiet lighting", "quote": "think about a rooftop bar and the lobby lighting"}],
                               "We should also think about a rooftop bar and the lobby lighting.", db_session, pid, 1)
    assert unmarked[0]["status"] == "proposed"  # same op without a cue: held, nothing replaced
    r = kn.commit_patch(db_session, project, unmarked, base_revision=kn.current_revision(db_session, pid), actor="memory_curator")["records"][0]
    assert r.status == "proposed" and r.conflicts_with_id == live.id
    assert [x.content for x in kn.active_records(db_session, pid, "tone")] == ["Warm and social"]
