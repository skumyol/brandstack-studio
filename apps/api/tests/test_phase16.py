import pytest
from app.models import User, Project, OutputDocument, ChatMessage, ChatThread


class TestDashboardStats:
    def test_dashboard_empty(self, client, auth_headers):
        """Dashboard stats work with no projects."""
        resp = client.get("/projects/dashboard/stats", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_projects"] >= 0
        assert "projects" in data
        assert "projects_by_type" in data

    def test_dashboard_with_project(self, client, auth_headers, db_session, auth_token):
        """Dashboard stats include project data."""
        token, user_id = auth_token
        project = Project(name="Dashboard Test", project_type="hotel", owner_id=user_id, stage="strategy")
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        # Add a chat message
        thread = ChatThread(project_id=project.id, workflow_step="intake", title="Test Thread")
        db_session.add(thread)
        db_session.commit()
        db_session.refresh(thread)
        msg = ChatMessage(
            project_id=project.id, user_id=user_id, role="user",
            content="Hello", thread_id=thread.id,
        )
        db_session.add(msg)
        db_session.commit()

        resp = client.get("/projects/dashboard/stats", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_projects"] >= 1
        assert data["total_messages"] >= 1
        # Find our project in the list
        proj = next(p for p in data["projects"] if p["id"] == project.id)
        assert proj["name"] == "Dashboard Test"
        assert proj["message_count"] >= 1
        assert "progress_pct" in proj
        assert "completed_steps" in proj
        assert "total_steps" in proj


class TestProjectAnalytics:
    def test_analytics(self, client, auth_headers, db_session, auth_token):
        """Project analytics endpoint returns detailed stats."""
        token, user_id = auth_token
        project = Project(name="Analytics Test", project_type="hotel", owner_id=user_id, stage="strategy")
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        # Add an output
        output = OutputDocument(
            project_id=project.id, title="Test Output",
            output_type="context_analysis", content_markdown="Test content",
            status="draft", version=1,
        )
        db_session.add(output)
        db_session.commit()

        resp = client.get(f"/projects/{project.id}/analytics", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["project_id"] == project.id
        assert data["project_name"] == "Analytics Test"
        assert "progress" in data
        assert "total_steps" in data["progress"]
        assert "completed_steps" in data["progress"]
        assert "percentage" in data["progress"]
        assert data["outputs"]["total"] >= 1
        assert "context_analysis" in data["outputs"]["by_type"]
        assert "activity" in data
        assert "brief" in data
        assert "last_activity" in data

    def test_analytics_no_outputs(self, client, auth_headers, db_session, auth_token):
        """Analytics works for project with no outputs."""
        token, user_id = auth_token
        project = Project(name="Empty Project", project_type="retail", owner_id=user_id, stage="strategy")
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        resp = client.get(f"/projects/{project.id}/analytics", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["outputs"]["total"] == 0
        assert data["outputs"]["by_type"] == {}
        assert data["outputs"]["by_status"] == {}


class TestNextStepEnhanced:
    def test_next_step_returns_suggestions(self, client, auth_headers, db_session, auth_token):
        """Next-step endpoint returns multiple suggestions and context."""
        token, user_id = auth_token
        project = Project(name="Next Step Test", project_type="hotel", owner_id=user_id, stage="strategy")
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        resp = client.get(f"/projects/{project.id}/next-step", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "step_key" in data
        assert "label" in data
        assert "suggestion" in data
        assert "suggestions" in data
        assert isinstance(data["suggestions"], list)
        assert len(data["suggestions"]) >= 1
        assert "context" in data
        assert "has_brief" in data["context"]
        assert "outputs_for_step" in data["context"]
        assert "chats_for_step" in data["context"]

    def test_next_step_no_brief_suggestion(self, client, auth_headers, db_session, auth_token):
        """When no brief exists and step is not intake, a brief suggestion is included."""
        token, user_id = auth_token
        project = Project(name="No Brief Test", project_type="hotel", owner_id=user_id, stage="strategy")
        db_session.add(project)
        db_session.commit()
        db_session.refresh(project)

        resp = client.get(f"/projects/{project.id}/next-step", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        if data["step_key"] != "intake" and not data["context"]["has_brief"]:
            brief_suggestions = [s for s in data["suggestions"] if "brief" in s.lower()]
            assert len(brief_suggestions) >= 1
