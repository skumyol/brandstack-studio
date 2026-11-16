"""Deterministic interleavings using independent production-style sessions."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Query, sessionmaker

from app.db.session import Base
from app.models import Artifact, Job, Project, ProjectRevision, User
from app.services import artifacts as A, jobs, knowledge as kn


@pytest.fixture
def sessions(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'concurrent.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, autoflush=False)
    with factory() as db:
        user = User(email="concurrency@example.com", password_hash="unused")
        db.add(user)
        db.flush()
        project = Project(name="Concurrent", project_type="hotel", owner_id=user.id)
        db.add(project)
        db.commit()
        pid = project.id
    yield factory, pid
    engine.dispose()


def test_patch_cannot_recompute_revision_after_concurrent_commit(sessions, monkeypatch):
    factory, pid = sessions
    original = kn.current_revision
    interleaved = False

    def read_then_compete(db, project_id):
        nonlocal interleaved
        revision = original(db, project_id)
        if not interleaved:
            interleaved = True
            with factory() as rival:
                kn.commit_patch(rival, rival.get(Project, pid),
                                [{"op": "add", "subject": "audience", "content": "New decision"}],
                                base_revision=0)
        return revision

    monkeypatch.setattr(kn, "current_revision", read_then_compete)
    with factory() as db:
        with pytest.raises(kn.StaleRevision):
            kn.commit_patch(db, db.get(Project, pid),
                            [{"op": "add", "subject": "audience", "content": "Stale worker"}],
                            base_revision=0)
        assert original(db, pid) == 1
        assert [r.content for r in kn.active_records(db, pid)] == ["New decision"]
        assert db.query(ProjectRevision).count() == 1


def test_parallel_claims_do_not_duplicate_or_run_two_project_jobs(sessions, monkeypatch):
    factory, pid = sessions
    with factory() as db:
        first_id = jobs.enqueue(db, pid, "critique.run").id
        second_id = jobs.enqueue(db, pid, "research.run").id
    original = Query.all
    interleaved = False

    def candidates_then_compete(query):
        nonlocal interleaved
        rows = original(query)
        if not interleaved and [d["name"] for d in query.column_descriptions] == ["id", "project_id"]:
            interleaved = True
            with factory() as rival:
                assert jobs.claim_next(rival).id == first_id
        return rows

    monkeypatch.setattr(Query, "all", candidates_then_compete)
    with factory() as db:
        assert jobs.claim_next(db) is None
    with factory() as db:
        assert db.get(Job, first_id).status == "running"
        assert db.get(Job, first_id).attempts == 1
        assert db.get(Job, second_id).status == "queued"
        assert db.get(Job, second_id).attempts == 0


def test_artifact_version_write_checks_database_after_captured_sections(sessions):
    factory, pid = sessions
    with factory() as db:
        art = A.create_artifact(db, db.get(Project, pid), "positioning", "Direction",
                                [{"title": "Idea", "body": "Initial draft"}])
        aid = art.id
        captured = A.sections_of(A.version_row(db, art))
        with factory() as rival:
            current = rival.get(Artifact, aid)
            A.edit_section(rival, current, "s1", body="User's latest text", actor="user", base_version=1)
        captured[0]["body"] = "Stale reconciliation"
        # The caller's ORM object still says version 1; the database is version 2.
        assert art.current_version == 1
        with pytest.raises(A.StaleArtifact):
            A._write_version(db, art, captured, "lead_strategist", "Stale result", base_version=1)
        assert art.current_version == 2
        assert A.sections_of(A.version_row(db, art))[0]["body"] == "User's latest text"
