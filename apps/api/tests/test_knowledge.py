"""Project knowledge: provenance, supersession, authority and stale-write protection."""
import json

from app.models import KnowledgeRecord, Project


def _project(client, auth_headers):
    return client.post("/projects", json={"name": "Hotel K", "project_type": "hotel"}, headers=auth_headers).json()["id"]


def _patch(client, auth_headers, pid, ops, base=None):
    if base is None:
        base = client.get(f"/projects/{pid}/knowledge", headers=auth_headers).json()["revision"]
    return client.post(f"/projects/{pid}/knowledge/patch", json={"base_revision": base, "ops": ops}, headers=auth_headers)


def _brief_fields(client, auth_headers, pid):
    brief = client.get(f"/projects/{pid}/brief", headers=auth_headers).json()
    cj = brief["content_json"]
    return (json.loads(cj) if isinstance(cj, str) else cj).get("fields", {})


def _first_key(client, auth_headers, pid):
    sections = client.get(f"/projects/{pid}/brief-fields", headers=auth_headers).json()["fields"]
    return sections[0]["fields"][0]["key"]


class TestRevision:
    def test_user_statement_is_accepted_and_reaches_brief(self, client, auth_headers):
        pid = _project(client, auth_headers)
        key = _first_key(client, auth_headers, pid)
        res = _patch(client, auth_headers, pid, [{"op": "add", "subject": key, "content": "Playful and youthful"}])
        assert res.status_code == 200
        rec = res.json()["records"][0]
        assert rec["status"] == "accepted" and rec["authority"] == "user_stated"
        assert _brief_fields(client, auth_headers, pid)[key] == "Playful and youthful"

    def test_revision_supersedes_and_keeps_history(self, client, auth_headers):
        pid = _project(client, auth_headers)
        key = _first_key(client, auth_headers, pid)
        first = _patch(client, auth_headers, pid, [{"op": "add", "subject": key, "content": "Playful"}]).json()["records"][0]
        second = _patch(client, auth_headers, pid, [
            {"op": "add", "subject": key, "content": "Sophisticated but unconventional", "reason": "Client found playful too casual"}
        ]).json()["records"][0]
        assert second["supersedes_id"] == first["id"]
        assert _brief_fields(client, auth_headers, pid)[key] == "Sophisticated but unconventional"
        chain = client.get(f"/projects/{pid}/knowledge/{second['id']}/history", headers=auth_headers).json()
        assert [r["content"] for r in chain] == ["Playful", "Sophisticated but unconventional"]
        assert chain[0]["status"] == "superseded"
        assert chain[1]["reason"] == "Client found playful too casual"

    def test_same_statement_is_idempotent(self, client, auth_headers):
        pid = _project(client, auth_headers)
        key = _first_key(client, auth_headers, pid)
        _patch(client, auth_headers, pid, [{"op": "add", "subject": key, "content": "Same"}])
        rev = client.get(f"/projects/{pid}/knowledge", headers=auth_headers).json()
        res = _patch(client, auth_headers, pid, [{"op": "add", "subject": key, "content": "Same"}], base=rev["revision"])
        assert res.status_code == 200
        assert len(client.get(f"/projects/{pid}/knowledge", headers=auth_headers).json()["records"]) == 1

    def test_stale_base_revision_is_refused(self, client, auth_headers):
        pid = _project(client, auth_headers)
        key = _first_key(client, auth_headers, pid)
        _patch(client, auth_headers, pid, [{"op": "add", "subject": key, "content": "A"}], base=0)
        stale = _patch(client, auth_headers, pid, [{"op": "add", "subject": key, "content": "B"}], base=0)
        assert stale.status_code == 409
        assert stale.json()["detail"]["current_revision"] == 1


class TestAuthority:
    def test_confirmed_decision_not_overwritten_by_agent(self, client, auth_headers, db_session):
        from app.services import knowledge as kn
        pid = _project(client, auth_headers)
        rec = _patch(client, auth_headers, pid, [{"op": "add", "subject": "positioning", "category": "decision",
                                                  "content": "Territory B", "authority": "user_confirmed"}]).json()["records"][0]
        project = db_session.get(Project, pid)
        out = kn.commit_patch(db_session, project, [
            {"op": "add", "subject": "positioning", "category": "decision", "content": "Territory A",
             "source_type": "agent_inference"}
        ], base_revision=kn.current_revision(db_session, pid), actor="memory_curator")
        proposal = out["records"][0]
        assert proposal.status == "proposed" and proposal.conflicts_with_id == rec["id"]
        live = [r.content for r in kn.active_records(db_session, pid, "positioning")]
        assert live == ["Territory B"]

    def test_agent_cannot_mint_user_confirmed(self, client, auth_headers, db_session):
        from app.services import knowledge as kn
        pid = _project(client, auth_headers)
        out = kn.commit_patch(db_session, db_session.get(Project, pid), [
            {"op": "add", "subject": "audience", "content": "Locals", "authority": "user_confirmed", "source_type": "agent_inference"}
        ], base_revision=0, actor="memory_curator")
        assert out["records"][0].authority == "inferred" and out["records"][0].status == "proposed"

    def test_accepting_conflicting_proposal_supersedes_target(self, client, auth_headers, db_session):
        from app.services import knowledge as kn
        pid = _project(client, auth_headers)
        old = _patch(client, auth_headers, pid, [{"op": "add", "subject": "positioning", "category": "decision",
                                                  "content": "B", "authority": "user_confirmed"}]).json()["records"][0]
        project = db_session.get(Project, pid)
        prop = kn.commit_patch(db_session, project, [
            {"op": "add", "subject": "positioning", "category": "decision", "content": "C", "source_type": "agent_inference"}
        ], base_revision=kn.current_revision(db_session, pid), actor="memory_curator")["records"][0]
        res = _patch(client, auth_headers, pid, [{"op": "accept", "target_id": prop.id, "reason": "User chose C"}])
        assert res.status_code == 200
        db_session.expire_all()
        assert db_session.get(KnowledgeRecord, old["id"]).status == "superseded"
        assert [r.content for r in kn.active_records(db_session, pid, "positioning")] == ["C"]

    def test_only_user_can_accept(self, client, auth_headers, db_session):
        from app.services import knowledge as kn
        pid = _project(client, auth_headers)
        project = db_session.get(Project, pid)
        prop = kn.commit_patch(db_session, project, [
            {"op": "add", "subject": "audience", "content": "x", "source_type": "agent_inference"}
        ], base_revision=0, actor="memory_curator")["records"][0]
        import pytest
        with pytest.raises(kn.KnowledgeError):
            kn.commit_patch(db_session, project, [{"op": "accept", "target_id": prop.id}],
                            base_revision=kn.current_revision(db_session, pid), actor="memory_curator")

    def test_context_block_marks_confirmed_and_open(self, client, auth_headers, db_session):
        from app.services import knowledge as kn
        pid = _project(client, auth_headers)
        _patch(client, auth_headers, pid, [{"op": "add", "subject": "positioning", "category": "decision",
                                            "content": "B", "authority": "user_confirmed"}])
        kn.commit_patch(db_session, db_session.get(Project, pid), [
            {"op": "add", "subject": "positioning", "category": "decision", "content": "A", "source_type": "agent_inference"}
        ], base_revision=kn.current_revision(db_session, pid), actor="memory_curator")
        block = kn.context_block(db_session, pid)
        assert "[DECISION/CONFIRMED] positioning: B" in block
        assert "OPEN" in block and "A" in block


class TestBackfill:
    def test_legacy_brief_imported_once(self, client, auth_headers):
        pid = _project(client, auth_headers)
        key = _first_key(client, auth_headers, pid)
        client.put(f"/projects/{pid}/brief", json={"content_markdown": "x", "content_json": {"fields": {key: "Legacy value"}}}, headers=auth_headers)
        assert client.post(f"/projects/{pid}/knowledge/backfill", headers=auth_headers).json()["imported"] == 1
        assert client.post(f"/projects/{pid}/knowledge/backfill", headers=auth_headers).json()["imported"] == 0


class TestMigrations:
    def test_interrupted_knowledge_upgrade_recovers_tables_and_indexes(self, tmp_path):
        from sqlalchemy import create_engine, inspect
        from alembic import command
        from app.db.migrations import alembic_config, legacy_tables
        from app.db.session import Base
        for partial in ("knowledge_records", "project_revisions"):
            eng = create_engine(f"sqlite:///{tmp_path / (partial + '.db')}")
            Base.metadata.create_all(eng, tables=legacy_tables(Base.metadata))
            with eng.begin() as conn:
                command.upgrade(alembic_config(connection=conn), "0001")
                Base.metadata.tables[partial].create(conn)
                for index in Base.metadata.tables[partial].indexes:
                    index.drop(conn)
            with eng.begin() as conn:
                command.upgrade(alembic_config(connection=conn), "head")
            inspector = inspect(eng)
            assert {"knowledge_records", "project_revisions"} <= set(inspector.get_table_names())
            assert "ix_knowledge_records_status" in {i["name"] for i in inspector.get_indexes("knowledge_records")}
            assert "ix_project_revisions_project_id" in {i["name"] for i in inspector.get_indexes("project_revisions")}
            eng.dispose()

    def test_alembic_upgrade_and_downgrade(self, tmp_path):
        from sqlalchemy import create_engine, inspect
        from alembic import command
        from app.db.migrations import alembic_config
        from app.db.session import Base
        from app.db.migrations import legacy_tables
        eng = create_engine(f"sqlite:///{tmp_path/'m.db'}")
        Base.metadata.create_all(eng, tables=legacy_tables(Base.metadata))
        with eng.begin() as conn:
            command.upgrade(alembic_config(connection=conn), "head")
        assert {"knowledge_records", "project_revisions"} <= set(inspect(eng).get_table_names())
        with eng.begin() as conn:
            command.downgrade(alembic_config(connection=conn), "0001")
        assert "knowledge_records" not in inspect(eng).get_table_names()


class TestEvidenceConflicts:
    def test_accepting_competing_proposals_updates_current_value_and_brief(self, client, auth_headers, db_session):
        from app.services import knowledge as kn
        pid = _project(client, auth_headers)
        key = "primary_guests"
        _patch(client, auth_headers, pid, [{"op": "add", "subject": key, "content": "Old audience",
                                           "authority": "user_confirmed"}])
        project = db_session.get(Project, pid)
        proposals = kn.commit_patch(db_session, project, [
            {"op": "add", "subject": key, "content": value, "source_type": "agent_inference"}
            for value in ("Local artists", "Visiting designers")
        ], base_revision=kn.current_revision(db_session, pid), actor="memory_curator")["records"]
        values = [(p.id, p.content) for p in proposals]
        for proposal_id, content in values:
            assert _patch(client, auth_headers, pid, [{"op": "accept", "target_id": proposal_id}]).status_code == 200
            assert _brief_fields(client, auth_headers, pid)[key] == content
        db_session.expire_all()
        assert [r.content for r in kn.active_records(db_session, pid, key)] == ["Visiting designers"]

    def test_accepting_competing_proposals_in_one_patch_has_one_live_value(self, client, auth_headers, db_session):
        from app.services import knowledge as kn
        pid = _project(client, auth_headers)
        _patch(client, auth_headers, pid, [{"op": "add", "subject": "audience", "content": "Old", "authority": "user_confirmed"}])
        project = db_session.get(Project, pid)
        proposals = kn.commit_patch(db_session, project, [
            {"op": "add", "subject": "audience", "content": value, "source_type": "agent_inference"}
            for value in ("Artists", "Designers")
        ], base_revision=1, actor="memory_curator")["records"]
        out = _patch(client, auth_headers, pid, [{"op": "accept", "target_id": p.id} for p in proposals])
        assert out.status_code == 200
        db_session.expire_all()
        assert [r.content for r in kn.active_records(db_session, pid, "audience")] == ["Designers"]

    def test_conflicting_document_facts_need_a_decision_but_user_statements_still_win(self, client, auth_headers, db_session):
        from app.models import Project
        from app.services import knowledge as kn
        pid = _project(client, auth_headers)
        project = db_session.get(Project, pid)
        doc = lambda c: {"op": "add", "subject": "opening", "content": c, "source_type": "document", "authority": "source_supported", "status": "accepted"}  # noqa: E731
        kn.commit_patch(db_session, project, [doc("March 2027")], base_revision=0, actor="source_analyst")
        out = kn.commit_patch(db_session, project, [doc("June 2027")], base_revision=kn.current_revision(db_session, pid), actor="source_analyst")
        parked = out["records"][0]
        assert parked.status == "proposed" and parked.conflicts_with_id  # order of reading must not decide
        assert [r.content for r in kn.active_records(db_session, pid, "opening")] == ["March 2027"]
        # a later statement by the user is stronger evidence and does supersede the document value
        out = kn.commit_patch(db_session, project, [{"op": "add", "subject": "opening", "content": "September 2027"}],
                              base_revision=kn.current_revision(db_session, pid), actor="user")
        assert out["records"][0].status == "accepted" and out["records"][0].supersedes_id
        assert [r.content for r in kn.active_records(db_session, pid, "opening")] == ["September 2027"]


class TestBriefPreservesProse:
    def _prose(self, client, auth_headers, pid, key):
        text = "# Our own brief\n\nHand-written context the strategist typed: the owner wants a quiet, bookish lobby.\n"
        client.put(f"/projects/{pid}/brief", json={"content_markdown": text, "content_json": {}}, headers=auth_headers)
        return text

    def test_free_form_brief_is_never_overwritten(self, client, auth_headers, db_session):
        from app.models import Project
        from app.services import knowledge as kn
        pid = _project(client, auth_headers)
        key = _first_key(client, auth_headers, pid)
        prose = self._prose(client, auth_headers, pid, key)
        project = db_session.get(Project, pid)
        kn.commit_patch(db_session, project, [{"op": "add", "subject": key, "content": "A quiet bookish hotel"}], base_revision=0)
        md = client.get(f"/projects/{pid}/brief", headers=auth_headers).json()["content_markdown"]
        assert md.startswith(prose.rstrip()) and "A quiet bookish hotel" in md  # prose intact, knowledge added in a block
        assert md.count(kn.KNOWLEDGE_START) == 1

    def test_repeated_syncs_replace_the_block_not_stack_it(self, client, auth_headers, db_session):
        from app.models import Project
        from app.services import knowledge as kn
        pid = _project(client, auth_headers)
        key = _first_key(client, auth_headers, pid)
        prose = self._prose(client, auth_headers, pid, key)
        project = db_session.get(Project, pid)
        kn.commit_patch(db_session, project, [{"op": "add", "subject": key, "content": "First value"}], base_revision=0)
        project = db_session.get(Project, pid)
        kn.commit_patch(db_session, project, [{"op": "add", "subject": key, "content": "Second value", "reason": "changed"}],
                        base_revision=kn.current_revision(db_session, pid))
        md = client.get(f"/projects/{pid}/brief", headers=auth_headers).json()["content_markdown"]
        assert md.count(kn.KNOWLEDGE_START) == 1 and "Second value" in md and "First value" not in md
        assert md.startswith(prose.rstrip())
        versions = client.get(f"/projects/{pid}/brief/versions", headers=auth_headers).json()
        assert any(v["content_markdown"].startswith(prose.rstrip()) for v in versions)  # earlier states stay recoverable

    def test_structured_briefs_still_regenerate_fully(self, client, auth_headers, db_session):
        from app.models import Project
        from app.services import knowledge as kn
        pid = _project(client, auth_headers)
        key = _first_key(client, auth_headers, pid)
        project = db_session.get(Project, pid)
        kn.commit_patch(db_session, project, [{"op": "add", "subject": key, "content": "Structured value"}], base_revision=0)
        md = client.get(f"/projects/{pid}/brief", headers=auth_headers).json()["content_markdown"]
        assert "Structured value" in md and kn.KNOWLEDGE_START not in md  # no marker noise for field-only briefs
