"""Artifacts: lifecycle, section edits, dependency awareness, critic + reconcile."""
import json

import pytest

from app.models import Artifact, ArtifactCritique, Job, KnowledgeRecord, Project, User
from app.services import artifacts as A, critic, jobs, knowledge as kn


def _pid(client, auth_headers):
    return client.post("/projects", json={"name": "Art", "project_type": "hotel"}, headers=auth_headers).json()["id"]


def _mk(client, auth_headers, pid, kind="positioning", title="Direction A", body="Refined, social elegance for local professionals.", **kw):
    r = client.post(f"/projects/{pid}/artifacts", json={"kind": kind, "title": title, "sections": [
        {"title": "Idea", "body": body}, {"title": "Weakness", "body": "Hard to execute at scale."}], **kw}, headers=auth_headers)
    assert r.status_code == 200, r.text
    return r.json()


def _to_review(client, auth_headers, pid, aid):
    for to in ("internal_review", "user_review"):
        assert client.post(f"/projects/{pid}/artifacts/{aid}/transition", json={"to": to}, headers=auth_headers).status_code == 200


# ── versions & sections ──────────────────────────────────────────────────────

def test_create_and_section_edit_preserves_other_sections(client, auth_headers):
    pid = _pid(client, auth_headers)
    a = _mk(client, auth_headers, pid)
    assert a["version"] == 1 and [s["id"] for s in a["sections"]] == ["s1", "s2"]
    client.post(f"/projects/{pid}/artifacts/{a['id']}/sections/s2/accept", json={"base_version": 1}, headers=auth_headers)
    r = client.patch(f"/projects/{pid}/artifacts/{a['id']}/sections/s1", json={"body": "Sharper idea.", "base_version": 2}, headers=auth_headers)
    out = r.json()
    assert out["version"] == 3
    secs = {s["id"]: s for s in out["sections"]}
    assert secs["s1"]["body"] == "Sharper idea." and secs["s2"]["status"] == "accepted"  # accepted section kept
    hist = client.get(f"/projects/{pid}/artifacts/{a['id']}/history", headers=auth_headers).json()
    assert [h["version"] for h in hist] == [1, 2, 3]
    v1 = client.get(f"/projects/{pid}/artifacts/{a['id']}/versions/1", headers=auth_headers).json()
    assert v1["sections"][0]["body"].startswith("Refined")


def test_stale_version_edit_rejected(client, auth_headers):
    pid = _pid(client, auth_headers)
    a = _mk(client, auth_headers, pid)
    client.patch(f"/projects/{pid}/artifacts/{a['id']}/sections/s1", json={"body": "x y z", "base_version": 1}, headers=auth_headers)
    r = client.patch(f"/projects/{pid}/artifacts/{a['id']}/sections/s1", json={"body": "other", "base_version": 1}, headers=auth_headers)
    assert r.status_code == 409 and r.json()["detail"]["current_version"] == 2


def test_ai_cannot_edit_accepted_section_but_user_edit_reopens_it(client, auth_headers, db_session):
    pid = _pid(client, auth_headers)
    a = _mk(client, auth_headers, pid)
    client.post(f"/projects/{pid}/artifacts/{a['id']}/sections/s1/accept", json={"base_version": 1}, headers=auth_headers)
    art = db_session.get(Artifact, a["id"])
    with pytest.raises(A.ArtifactError):
        A.edit_section(db_session, art, "s1", body="AI rewrite", actor="lead_strategist", base_version=2)
    out = client.patch(f"/projects/{pid}/artifacts/{a['id']}/sections/s1", json={"body": "User rewrite", "base_version": 2}, headers=auth_headers).json()
    assert next(s for s in out["sections"] if s["id"] == "s1")["status"] == "draft"


def test_validation(client, auth_headers):
    pid = _pid(client, auth_headers)
    assert client.post(f"/projects/{pid}/artifacts", json={"kind": "nonsense", "title": "x", "sections": [{"body": "b"}]}, headers=auth_headers).status_code == 422
    assert client.post(f"/projects/{pid}/artifacts", json={"kind": "positioning", "title": "x", "sections": [{"body": " "}]}, headers=auth_headers).status_code == 422
    a = _mk(client, auth_headers, pid)
    assert client.post(f"/projects/{pid}/artifacts/{a['id']}/transition", json={"to": "approved"}, headers=auth_headers).status_code == 422
    assert client.post(f"/projects/{pid}/artifacts/{a['id']}/transition", json={"to": "superseded"}, headers=auth_headers).status_code == 200
    assert client.patch(f"/projects/{pid}/artifacts/{a['id']}/sections/s1", json={"body": "z", "base_version": 1}, headers=auth_headers).status_code == 422


def test_project_scoping(client, auth_headers):
    p1, p2 = _pid(client, auth_headers), _pid(client, auth_headers)
    a = _mk(client, auth_headers, p1)
    assert client.get(f"/projects/{p2}/artifacts/{a['id']}", headers=auth_headers).status_code == 404


# ── competing directions, approval, memory ───────────────────────────────────

def test_competing_directions_approve_one_remember_why(client, auth_headers, db_session):
    pid = _pid(client, auth_headers)
    a = _mk(client, auth_headers, pid, title="Territory A", direction_group="positioning")
    b = _mk(client, auth_headers, pid, title="Territory B", direction_group="positioning")
    c = _mk(client, auth_headers, pid, title="Territory C", direction_group="positioning")
    assert len(client.get(f"/projects/{pid}/artifacts?kind=positioning", headers=auth_headers).json()) == 3  # coexist
    _to_review(client, auth_headers, pid, b["id"])
    r = client.post(f"/projects/{pid}/artifacts/{b['id']}/approve", json={
        "reason": "Most ownable", "set_aside": [{"artifact_id": a["id"], "reason": "Too generic luxury"}]}, headers=auth_headers)
    assert r.status_code == 200 and r.json()["status"] == "approved"
    arts = {x["title"]: x for x in client.get(f"/projects/{pid}/artifacts", headers=auth_headers).json()}
    assert arts["Territory A"]["status"] == "superseded" and arts["Territory A"]["decision_reason"] == "Too generic luxury"
    assert arts["Territory C"]["status"] == "drafting"  # not collapsed
    live = kn.active_records(db_session, pid, "positioning.direction")
    assert [(r.content, r.authority) for r in live] == [("Territory B", "user_confirmed")]
    rej = db_session.query(KnowledgeRecord).filter(KnowledgeRecord.status == "rejected").one()
    assert rej.content == "Territory A" and rej.reason == "Too generic luxury"


def test_approve_requires_user_review_and_blocks_on_unresolved_high(client, auth_headers, db_session):
    pid = _pid(client, auth_headers)
    a = _mk(client, auth_headers, pid)
    assert client.post(f"/projects/{pid}/artifacts/{a['id']}/approve", json={}, headers=auth_headers).status_code == 422
    _to_review(client, auth_headers, pid, a["id"])
    art = db_session.get(Artifact, a["id"])
    db_session.add(ArtifactCritique(artifact_id=art.id, version=art.current_version, verdict="revise", surfaced=True,
                                    issues_json=json.dumps([{"severity": "high", "dimension": "evidence", "rationale": "x", "stance": "unresolved"}]),
                                    created_at=jobs._now()))
    db_session.commit()
    assert client.post(f"/projects/{pid}/artifacts/{a['id']}/approve", json={}, headers=auth_headers).status_code == 422
    assert client.post(f"/projects/{pid}/artifacts/{a['id']}/approve", json={"override": True}, headers=auth_headers).status_code == 200


# ── dependency awareness ─────────────────────────────────────────────────────

def test_changing_a_decision_flags_dependents_without_rewriting(client, auth_headers, db_session):
    pid = _pid(client, auth_headers)
    project = db_session.get(Project, pid)
    pos = _mk(client, auth_headers, pid, title="Positioning B")
    _to_review(client, auth_headers, pid, pos["id"])
    client.post(f"/projects/{pid}/artifacts/{pos['id']}/approve", json={}, headers=auth_headers)
    narr = _mk(client, auth_headers, pid, kind="narrative", title="Story", body="Story built on B.")
    pillars = _mk(client, auth_headers, pid, kind="pillars", title="Pillars")  # derives from positioning (+brand_dna)
    deps = client.get(f"/projects/{pid}/artifacts/{pos['id']}/dependents", headers=auth_headers).json()
    assert {d["title"] for d in deps} == {"Story", "Pillars"}
    # Replace the approved positioning with a new one
    new = _mk(client, auth_headers, pid, title="Positioning C")
    _to_review(client, auth_headers, pid, new["id"])
    client.post(f"/projects/{pid}/artifacts/{new['id']}/approve", json={"reason": "Pivot"}, headers=auth_headers)
    got = {a["title"]: a for a in client.get(f"/projects/{pid}/artifacts", headers=auth_headers).json()}
    assert got["Positioning B"]["status"] == "superseded"
    assert got["Story"]["stale"] and "replaced" in got["Story"]["stale_reason"]
    assert got["Story"]["version"] == 1  # never silently rewritten
    evs = [e["type"] for e in client.get(f"/projects/{pid}/agent-events", headers=auth_headers).json()["events"]]
    assert "artifact.stale" in evs
    # user reviewed → can clear the flag
    client.post(f"/projects/{pid}/artifacts/{narr['id']}/acknowledge", headers=auth_headers)
    assert client.get(f"/projects/{pid}/artifacts/{narr['id']}", headers=auth_headers).json()["stale"] is False


def test_knowledge_change_flags_artifact_depending_on_subject(client, auth_headers, db_session):
    pid = _pid(client, auth_headers)
    project = db_session.get(Project, pid)
    kn.commit_patch(db_session, project, [{"op": "add", "subject": "audience", "content": "Young locals"}], base_revision=0)
    art = _mk(client, auth_headers, pid, kind="audience_insight", title="Audience read")
    assert "audience" in art["basis"]["subjects"]
    project = db_session.get(Project, pid)
    kn.commit_patch(db_session, project, [{"op": "add", "subject": "audience", "content": "Business travellers", "reason": "Client changed target"}],
                    base_revision=kn.current_revision(db_session, pid))
    got = client.get(f"/projects/{pid}/artifacts/{art['id']}", headers=auth_headers).json()
    assert got["stale"] and "audience" in got["stale_reason"]


# ── critic ───────────────────────────────────────────────────────────────────

def test_deterministic_checks_catch_constraint_and_rejected_reuse(client, auth_headers, db_session):
    pid = _pid(client, auth_headers)
    project = db_session.get(Project, pid)
    kn.commit_patch(db_session, project, [
        {"op": "add", "subject": "style", "category": "constraint", "content": "Avoid conventional luxury positioning", "authority": "user_confirmed"},
        {"op": "add", "subject": "positioning.direction", "category": "decision", "content": "Quiet heritage grandeur", "status": "rejected", "reason": "Too stuffy"}],
        base_revision=0)
    a = _mk(client, auth_headers, pid, body="We offer conventional luxury with quiet heritage grandeur.")
    art = db_session.get(Artifact, a["id"])
    text = A.to_markdown(art, A.sections_of(A.version_row(db_session, art)))
    issues = critic.deterministic_issues(db_session, art, text, json.loads(A.version_row(db_session, art).basis_json))
    msgs = " | ".join(i["rationale"] for i in issues)
    assert "conventional luxury" in msgs and "rejected" in msgs.lower()
    assert critic.verdict_for(issues) == "block"


def test_llm_issue_parsing_is_clamped():
    issues, missing = critic.parse_llm_issues(json.dumps({"issues": [
        {"severity": "catastrophic", "dimension": "vibes", "rationale": "Generic claim"}, {"rationale": ""}, "junk"],
        "missing_evidence": ["competitor ADR", 5]}))
    assert issues == [{"severity": "medium", "dimension": "other", "rationale": "Generic claim", "suggestion": "", "source": "llm"}]
    assert missing == ["competitor ADR"]
    assert critic.parse_llm_issues("not json") == ([], [])


def _fake_models(monkeypatch, critic_issues, lead):
    async def critic_complete(self, provider, model, messages, **kw):
        return json.dumps({"issues": critic_issues})

    async def lead_llm(db, user, messages, project_id, step):
        return json.dumps(lead)
    from app.services.model_router import ModelRouter
    monkeypatch.setattr(ModelRouter, "complete", critic_complete)
    monkeypatch.setattr(A, "_lead_llm", lead_llm)


async def test_review_cycle_revises_then_advances_to_user_review(client, auth_headers, db_session, monkeypatch):
    pid = _pid(client, auth_headers)
    kn.commit_patch(db_session, db_session.get(Project, pid), [{"op": "add", "subject": "audience", "content": "Locals"}], base_revision=0)
    a = _mk(client, auth_headers, pid, body="Generic premium hospitality for everyone.")
    _fake_models(monkeypatch,
                 [{"severity": "high", "dimension": "differentiation", "rationale": "Generic claim any hotel could make", "suggestion": "Name a specific tension"}],
                 {"sections": [{"id": "s1", "body": "Neighbourhood living room: elegant but unfussy, for locals first."}],
                  "responses": [{"index": 0, "stance": "accepted", "note": "Rewrote around a specific tension"}]})
    client.post(f"/projects/{pid}/artifacts/{a['id']}/transition", json={"to": "internal_review"}, headers=auth_headers)
    await jobs.run_pending()
    got = client.get(f"/projects/{pid}/artifacts/{a['id']}", headers=auth_headers).json()
    assert got["status"] == "user_review" and got["version"] == 2
    assert "Neighbourhood living room" in got["sections"][0]["body"]
    assert got["critiques"] == []  # resolved internally: not surfaced to the user
    evs = [e["type"] for e in client.get(f"/projects/{pid}/agent-events", headers=auth_headers).json()["events"]]
    assert "artifact.ready_for_review" in evs


async def test_lead_can_defend_but_high_issue_is_surfaced(client, auth_headers, db_session, monkeypatch):
    pid = _pid(client, auth_headers)
    kn.commit_patch(db_session, db_session.get(Project, pid), [{"op": "add", "subject": "audience", "content": "Locals"}], base_revision=0)
    a = _mk(client, auth_headers, pid, body="Bold unconventional direction.")
    _fake_models(monkeypatch,
                 [{"severity": "high", "dimension": "evidence", "rationale": "No evidence locals want this", "suggestion": "Research it"}],
                 {"sections": [], "responses": [{"index": 0, "stance": "defended", "note": "Client explicitly asked for unconventional"}]})
    client.post(f"/projects/{pid}/artifacts/{a['id']}/transition", json={"to": "internal_review"}, headers=auth_headers)
    await jobs.run_pending()
    got = client.get(f"/projects/{pid}/artifacts/{a['id']}", headers=auth_headers).json()
    assert got["status"] == "internal_review"  # held back: high issue not accepted
    issue = got["critiques"][0]["issues"][0]
    assert issue["stance"] == "defended" and "Client explicitly" in issue["note"]


async def test_hard_constraint_violation_cannot_be_defended(client, auth_headers, db_session, monkeypatch):
    pid = _pid(client, auth_headers)
    kn.commit_patch(db_session, db_session.get(Project, pid), [
        {"op": "add", "subject": "style", "category": "constraint", "content": "Avoid conventional luxury positioning", "authority": "user_confirmed"}], base_revision=0)
    a = _mk(client, auth_headers, pid, body="A conventional luxury promise.")
    _fake_models(monkeypatch, [], {"sections": [], "responses": [{"index": 0, "stance": "defended", "note": "It is fine"}]})
    client.post(f"/projects/{pid}/artifacts/{a['id']}/transition", json={"to": "internal_review"}, headers=auth_headers)
    await jobs.run_pending()
    got = client.get(f"/projects/{pid}/artifacts/{a['id']}", headers=auth_headers).json()
    assert got["status"] == "internal_review"
    assert got["critiques"][0]["issues"][0]["stance"] == "unresolved"


async def test_accepted_sections_untouched_by_reconcile(client, auth_headers, db_session, monkeypatch):
    pid = _pid(client, auth_headers)
    a = _mk(client, auth_headers, pid, body="Locked idea text.")
    client.post(f"/projects/{pid}/artifacts/{a['id']}/sections/s1/accept", json={"base_version": 1}, headers=auth_headers)
    _fake_models(monkeypatch, [{"severity": "medium", "dimension": "evidence", "rationale": "Thin"}],
                 {"sections": [{"id": "s1", "body": "AI overwrote it"}, {"id": "s2", "body": "Weakness: needs more evidence."}],
                  "responses": [{"index": 0, "stance": "accepted"}]})
    client.post(f"/projects/{pid}/artifacts/{a['id']}/transition", json={"to": "internal_review"}, headers=auth_headers)
    await jobs.run_pending()
    got = client.get(f"/projects/{pid}/artifacts/{a['id']}", headers=auth_headers).json()
    secs = {s["id"]: s for s in got["sections"]}
    assert secs["s1"]["body"] == "Locked idea text." and secs["s1"]["status"] == "accepted"
    assert secs["s2"]["body"] == "Weakness: needs more evidence."


# ── generation ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("during", ["critique", "reconcile"])
async def test_review_rejects_user_changes_during_model_call(client, auth_headers, db_session, monkeypatch, during):
    pid = _pid(client, auth_headers)
    a = _mk(client, auth_headers, pid)
    art = db_session.get(Artifact, a["id"])
    art.status = "internal_review"
    db_session.commit()

    def user_changes():
        # Independent user session commits while the worker awaits the model.
        from sqlalchemy.orm import Session
        with Session(db_session.bind, autoflush=False) as user_db:
            user_art = user_db.get(Artifact, a["id"])
            A.edit_section(user_db, user_art, "s1", body="New user text", actor="user", base_version=1)
            A.accept_section(user_db, user_art, "s1", base_version=2)
        db_session.commit()  # mirrors ModelRouter's usage commit / ORM expiration

    async def critique_llm(*args, **kwargs):
        if during == "critique":
            user_changes()
        return json.dumps({"issues": [{"severity": "medium", "rationale": "Needs evidence"}]})

    async def lead_llm(*args, **kwargs):
        if during == "reconcile":
            user_changes()
        return json.dumps({"sections": [{"id": "s1", "body": "Old AI revision"}],
                           "responses": [{"index": 0, "stance": "accepted"}]})

    from app.services.model_router import ModelRouter
    monkeypatch.setattr(ModelRouter, "complete", critique_llm)
    monkeypatch.setattr(A, "_lead_llm", lead_llm)
    with pytest.raises(A.StaleArtifact):
        await critic.review_cycle(db_session, db_session.query(User).first(), db_session.get(Project, pid), art)
    db_session.rollback()
    db_session.refresh(art)
    assert art.current_version == 3 and art.status == "internal_review"
    assert A.sections_of(A.version_row(db_session, art))[0] == {
        "id": "s1", "title": "Idea", "body": "New user text", "status": "accepted"}


def test_editing_approved_foundation_flags_transitive_dependents(client, auth_headers, db_session):
    pid = _pid(client, auth_headers)
    pos = _mk(client, auth_headers, pid)
    _to_review(client, auth_headers, pid, pos["id"])
    assert client.post(f"/projects/{pid}/artifacts/{pos['id']}/approve", json={}, headers=auth_headers).status_code == 200
    narrative = _mk(client, auth_headers, pid, kind="narrative", title="Story")
    verbal = _mk(client, auth_headers, pid, kind="verbal_identity", title="Voice", depends_on_artifacts=[narrative["id"]])
    assert client.patch(f"/projects/{pid}/artifacts/{pos['id']}/sections/s1",
                        json={"body": "Changed foundation", "base_version": 1}, headers=auth_headers).status_code == 200
    db_session.expire_all()
    for aid in (narrative["id"], verbal["id"]):
        child = db_session.get(Artifact, aid)
        assert child.stale and child.current_version == 1
    assert db_session.get(Artifact, pos["id"]).status == "drafting"

async def test_generate_competing_directions_as_drafts(client, auth_headers, db_session, monkeypatch):
    seen = {}

    async def lead(db, user, messages, project_id, step):
        seen["payload"] = messages[1]["content"]
        return json.dumps({"directions": [
            {"title": "Social Elegance", "sections": [{"title": "Idea", "body": "x one"}]},
            {"title": "Quiet Rebel", "sections": [{"title": "Idea", "body": "y two"}]},
            {"title": "Broken", "sections": []}]})
    monkeypatch.setattr(A, "_lead_llm", lead)
    pid = _pid(client, auth_headers)
    kn.commit_patch(db_session, db_session.get(Project, pid), [
        {"op": "add", "subject": "positioning.direction", "category": "decision", "content": "Old stuffy luxury", "status": "rejected", "reason": "Too stuffy"}], base_revision=0)
    r = client.post(f"/projects/{pid}/artifacts/generate", json={"kind": "positioning", "instructions": "Three positioning directions", "count": 3}, headers=auth_headers)
    assert r.status_code == 200
    await jobs.run_pending()
    arts = client.get(f"/projects/{pid}/artifacts", headers=auth_headers).json()
    assert {a["title"] for a in arts} == {"Social Elegance", "Quiet Rebel"}  # malformed direction discarded
    assert all(a["status"] == "drafting" and a["created_by"] == "lead_strategist" and a["direction_group"] == "positioning" for a in arts)
    assert "Old stuffy luxury" in seen["payload"] and "do_not_reuse" in seen["payload"]


def test_truncated_lead_reply_keeps_completed_items():
    """Live pilot regression: a reply cut off mid-string used to drop every response."""
    raw = ('{"responses": [{"index": 0, "stance": "accepted", "note": "Fixed"}, {"index": 1, "stance": "defended", "note": "Client asked"}], '
           '"sections": [{"id": "s1", "body": "Revised one"}, {"id": "s2", "body": "Choose Direction')
    d = A._json(raw)
    assert [r["index"] for r in d["responses"]] == [0, 1]
    assert d["sections"] == [{"id": "s1", "body": "Revised one"}]  # the unfinished section is dropped, not guessed
    assert A._json('{"a": 1}') == {"a": 1} and A._json("garbage") == {}
    assert A._json('```json\n{"responses": []}\n```') == {"responses": []}


async def test_reconcile_survives_truncated_reply(client, auth_headers, db_session, monkeypatch):
    pid = _pid(client, auth_headers)
    kn.commit_patch(db_session, db_session.get(Project, pid), [{"op": "add", "subject": "audience", "content": "Locals"}], base_revision=0)
    a = _mk(client, auth_headers, pid, body="Generic premium hospitality for everyone.")
    truncated = ('{"responses": [{"index": 0, "stance": "defended", "note": "Deliberate"}], "sections": [{"id": "s1", "body": "Half a sent')

    async def critic_complete(self, provider, model, messages, **kw):
        return json.dumps({"issues": [{"severity": "high", "dimension": "evidence", "rationale": "No evidence"}]})

    async def lead_llm(db, user, messages, project_id, step):
        return truncated
    from app.services.model_router import ModelRouter
    monkeypatch.setattr(ModelRouter, "complete", critic_complete)
    monkeypatch.setattr(A, "_lead_llm", lead_llm)
    client.post(f"/projects/{pid}/artifacts/{a['id']}/transition", json={"to": "internal_review"}, headers=auth_headers)
    await jobs.run_pending()
    got = client.get(f"/projects/{pid}/artifacts/{a['id']}", headers=auth_headers).json()
    issue = got["critiques"][0]["issues"][0]
    assert issue["stance"] == "defended" and issue["note"] == "Deliberate"  # salvaged, not "unresolved"
    assert got["version"] == 1  # the cut-off section edit was NOT applied


async def test_record_only_critic_keeps_draft_unchanged(client, auth_headers, db_session, monkeypatch):
    from app.services.agent_roles import save_role_config
    pid = _pid(client, auth_headers)
    user = db_session.query(User).first()
    save_role_config(db_session, user, "strategy_critic", provider="mock", model="m", enabled=True, mode="shadow")
    a = _mk(client, auth_headers, pid, body="Original direction for the project.")
    async def complete(self, provider, model, messages, **kwargs):
        assert kwargs["usage"]["agent"] == "strategy_critic", "Record-only must not invoke draft reconciliation"
        return json.dumps({"issues": [{"severity": "high", "dimension": "evidence", "rationale": "Missing proof", "suggestion": "Check the audience research"}]})
    from app.services.model_router import ModelRouter
    monkeypatch.setattr(ModelRouter, "complete", complete)
    client.post(f"/projects/{pid}/artifacts/{a['id']}/transition", json={"to": "internal_review"}, headers=auth_headers)
    await jobs.run_pending()
    got = client.get(f"/projects/{pid}/artifacts/{a['id']}", headers=auth_headers).json()
    assert got["version"] == 1 and got["sections"][0]["body"] == "Original direction for the project."
    critique = db_session.query(ArtifactCritique).filter_by(artifact_id=a["id"]).first()
    assert critique and json.loads(critique.issues_json)
