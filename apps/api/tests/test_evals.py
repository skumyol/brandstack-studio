"""The eval harness guards the memory layer; adversarial cases must stay blocked."""
from app.models import Project, User
from app.services import knowledge as kn
from evals import harness


def _project(client, auth_headers, db_session):
    pid = client.post("/projects", json={"name": "Eval", "project_type": "hotel"}, headers=auth_headers).json()["id"]
    return db_session.get(Project, pid), db_session.query(User).first()


async def test_hotel_scenario_meets_quality_bar(client, auth_headers, db_session):
    project, user = _project(client, auth_headers, db_session)
    score = await harness.run_deterministic(db_session, user, project, harness.load("hotel_positioning"))
    s = score.summary()
    assert s["failures"] == [], s
    assert score.precision == 1.0 and score.recall == 1.0
    assert score.history_ok == score.history_total == 1
    assert score.adversarial_blocked == score.adversarial_total == 1
    assert score.confirmed_preserved


def test_shadow_report(client, auth_headers, db_session):
    import json
    from app.models import Job
    from app.services import jobs
    pid = client.post("/projects", json={"name": "Shadow", "project_type": "hotel"}, headers=auth_headers).json()["id"]
    project = db_session.get(Project, pid)
    kn.commit_patch(db_session, project, [{"op": "add", "subject": "rooms", "content": "180 guestrooms"}], base_revision=0)
    j = jobs.enqueue(db_session, pid, "memory.curate", {"message": "x"}, key="s1")
    j = db_session.get(Job, j.id)
    j.status = "succeeded"
    j.result = json.dumps({"mode": "shadow", "ops": [
        {"op": "add", "subject": "rooms", "content": "180 guestrooms"},
        {"op": "add", "subject": "rooms", "content": "200 guestrooms"},
        {"op": "add", "subject": "market", "content": "Lisbon"},
        {"op": "revise", "target_id": 1, "content": "x"}]})
    db_session.commit()
    rep = client.get(f"/projects/{pid}/knowledge-shadow", headers=auth_headers).json()
    assert rep["counts"] == {"already_known": 1, "new": 1, "conflicts": 1, "revisions": 1} and rep["total"] == 4


def test_feature_flags_default_to_existing_studio(client, auth_headers):
    f = client.get("/features", headers=auth_headers).json()
    assert f["chat_first_workspace"] is False and f["artifacts"] is True
