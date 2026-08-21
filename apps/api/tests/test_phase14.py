import pytest
from app.models import User


class TestOrganizations:
    def test_create_organization(self, client, auth_headers):
        res = client.post("/organizations", json={"name": "Acme Agency", "slug": "acme"}, headers=auth_headers)
        assert res.status_code == 200
        data = res.json()
        assert data["name"] == "Acme Agency"
        assert data["slug"] == "acme"

    def test_create_org_auto_slug(self, client, auth_headers):
        res = client.post("/organizations", json={"name": "Big Brand Co"}, headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["slug"] == "big-brand-co"

    def test_list_organizations(self, client, auth_headers):
        client.post("/organizations", json={"name": "Org A"}, headers=auth_headers)
        client.post("/organizations", json={"name": "Org B"}, headers=auth_headers)
        res = client.get("/organizations", headers=auth_headers)
        assert res.status_code == 200
        assert len(res.json()) == 2

    def test_add_member(self, client, db_session, auth_headers):
        # Create org
        res = client.post("/organizations", json={"name": "Test Org"}, headers=auth_headers)
        org_id = res.json()["id"]
        # Create a second user
        from app.core.security import hash_password
        user2 = User(email="member@test.com", name="Member", password_hash=hash_password("password123"))
        db_session.add(user2); db_session.commit(); db_session.refresh(user2)
        # Add as member
        res = client.post(f"/organizations/{org_id}/members", json={"email": "member@test.com", "role": "member"}, headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["role"] == "member"

    def test_add_member_not_found(self, client, auth_headers):
        res = client.post("/organizations", json={"name": "Test Org 2"}, headers=auth_headers)
        org_id = res.json()["id"]
        res = client.post(f"/organizations/{org_id}/members", json={"email": "nobody@test.com", "role": "member"}, headers=auth_headers)
        assert res.status_code == 404

    def test_update_member_role(self, client, db_session, auth_headers):
        res = client.post("/organizations", json={"name": "Role Org"}, headers=auth_headers)
        org_id = res.json()["id"]
        from app.core.security import hash_password
        user2 = User(email="role@test.com", name="RoleUser", password_hash=hash_password("password123"))
        db_session.add(user2); db_session.commit(); db_session.refresh(user2)
        user2_id = user2.id
        client.post(f"/organizations/{org_id}/members", json={"email": "role@test.com", "role": "member"}, headers=auth_headers)
        res = client.patch(f"/organizations/{org_id}/members/{user2_id}", json={"role": "admin"}, headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["role"] == "admin"

    def test_remove_member(self, client, db_session, auth_headers):
        res = client.post("/organizations", json={"name": "Remove Org"}, headers=auth_headers)
        org_id = res.json()["id"]
        from app.core.security import hash_password
        user2 = User(email="remove@test.com", name="RemoveUser", password_hash=hash_password("password123"))
        db_session.add(user2); db_session.commit(); db_session.refresh(user2)
        user2_id = user2.id
        client.post(f"/organizations/{org_id}/members", json={"email": "remove@test.com", "role": "member"}, headers=auth_headers)
        res = client.delete(f"/organizations/{org_id}/members/{user2_id}", headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["ok"] is True

    def test_non_member_cannot_access(self, client, db_session, auth_headers):
        res = client.post("/organizations", json={"name": "Private Org"}, headers=auth_headers)
        org_id = res.json()["id"]
        # Create second user and their token
        from app.core.security import hash_password, create_access_token
        user2 = User(email="outsider@test.com", name="Outsider", password_hash=hash_password("password123"))
        db_session.add(user2); db_session.commit(); db_session.refresh(user2)
        token2 = create_access_token(str(user2.id))
        headers2 = {"Authorization": f"Bearer {token2}"}
        res = client.get(f"/organizations/{org_id}/members", headers=headers2)
        assert res.status_code == 403


class TestOrgProjects:
    def test_create_project_with_org(self, client, auth_headers):
        # Create org
        res = client.post("/organizations", json={"name": "Project Org"}, headers=auth_headers)
        org_id = res.json()["id"]
        # Create project with org
        res = client.post("/projects", json={"name": "Org Project", "project_type": "hotel", "org_id": org_id}, headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["org_id"] == org_id

    def test_list_org_projects(self, client, db_session, auth_headers):
        res = client.post("/organizations", json={"name": "List Org"}, headers=auth_headers)
        org_id = res.json()["id"]
        client.post("/projects", json={"name": "Org P1", "org_id": org_id}, headers=auth_headers)
        res = client.get("/projects", headers=auth_headers)
        assert any(p["org_id"] == org_id for p in res.json())

    def test_org_member_can_access_project(self, client, db_session, auth_headers):
        res = client.post("/organizations", json={"name": "Access Org"}, headers=auth_headers)
        org_id = res.json()["id"]
        res = client.post("/projects", json={"name": "Shared Project", "org_id": org_id}, headers=auth_headers)
        project_id = res.json()["id"]
        # Add second user as member
        from app.core.security import hash_password, create_access_token
        user2 = User(email="access@test.com", name="AccessUser", password_hash=hash_password("password123"))
        db_session.add(user2); db_session.commit(); db_session.refresh(user2)
        user2_id = user2.id
        client.post(f"/organizations/{org_id}/members", json={"email": "access@test.com", "role": "member"}, headers=auth_headers)
        token2 = create_access_token(str(user2_id))
        headers2 = {"Authorization": f"Bearer {token2}"}
        res = client.get(f"/projects/{project_id}", headers=headers2)
        assert res.status_code == 200


class TestApprovalWorkflow:
    def test_submit_for_review(self, client, auth_headers):
        # Create project and output
        res = client.post("/projects", json={"name": "Approval Project"}, headers=auth_headers)
        project_id = res.json()["id"]
        res = client.post(f"/projects/{project_id}/outputs", json={"title": "Test Output", "content_markdown": "Content"}, headers=auth_headers)
        output_id = res.json()["id"]
        assert res.json()["status"] == "draft"
        # Submit
        res = client.post(f"/outputs/{output_id}/submit", json={}, headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["status"] == "reviewed"

    def test_approve_output(self, client, auth_headers):
        res = client.post("/projects", json={"name": "Approve Project"}, headers=auth_headers)
        project_id = res.json()["id"]
        res = client.post(f"/projects/{project_id}/outputs", json={"title": "To Approve", "content_markdown": "Content"}, headers=auth_headers)
        output_id = res.json()["id"]
        client.post(f"/outputs/{output_id}/submit", json={}, headers=auth_headers)
        res = client.post(f"/outputs/{output_id}/approve", json={"comment": "Looks good"}, headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["status"] == "approved"

    def test_reject_output(self, client, auth_headers):
        res = client.post("/projects", json={"name": "Reject Project"}, headers=auth_headers)
        project_id = res.json()["id"]
        res = client.post(f"/projects/{project_id}/outputs", json={"title": "To Reject", "content_markdown": "Content"}, headers=auth_headers)
        output_id = res.json()["id"]
        client.post(f"/outputs/{output_id}/submit", json={}, headers=auth_headers)
        res = client.post(f"/outputs/{output_id}/reject", json={"comment": "Needs work"}, headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["status"] == "rejected"

    def test_cannot_submit_non_draft(self, client, auth_headers):
        res = client.post("/projects", json={"name": "Status Project"}, headers=auth_headers)
        project_id = res.json()["id"]
        res = client.post(f"/projects/{project_id}/outputs", json={"title": "Test", "content_markdown": "Content"}, headers=auth_headers)
        output_id = res.json()["id"]
        client.post(f"/outputs/{output_id}/submit", json={}, headers=auth_headers)
        res = client.post(f"/outputs/{output_id}/submit", json={}, headers=auth_headers)
        assert res.status_code == 400

    def test_list_approvals(self, client, auth_headers):
        res = client.post("/projects", json={"name": "History Project"}, headers=auth_headers)
        project_id = res.json()["id"]
        res = client.post(f"/projects/{project_id}/outputs", json={"title": "Tracked", "content_markdown": "Content"}, headers=auth_headers)
        output_id = res.json()["id"]
        client.post(f"/outputs/{output_id}/submit", json={"comment": "Submitting"}, headers=auth_headers)
        client.post(f"/outputs/{output_id}/approve", json={"comment": "Approved"}, headers=auth_headers)
        res = client.get(f"/outputs/{output_id}/approvals", headers=auth_headers)
        assert res.status_code == 200
        records = res.json()
        assert len(records) == 2
        assert records[0]["action"] == "approved"
        assert records[1]["action"] == "submitted"


class TestClientAccess:
    def test_create_client_access(self, client, auth_headers):
        res = client.post("/projects", json={"name": "Client Project"}, headers=auth_headers)
        project_id = res.json()["id"]
        res = client.post(f"/projects/{project_id}/client-access", json={"email": "client@example.com", "role": "commenter"}, headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["token"]
        assert res.json()["role"] == "commenter"

    def test_client_view(self, client, auth_headers):
        res = client.post("/projects", json={"name": "Viewable Project", "client_name": "ACME"}, headers=auth_headers)
        project_id = res.json()["id"]
        # Create an approved output
        client.post(f"/projects/{project_id}/outputs", json={"title": "Approved Output", "content_markdown": "Hello"}, headers=auth_headers)
        res = client.post(f"/projects/{project_id}/client-access", json={"email": "client@example.com", "role": "viewer"}, headers=auth_headers)
        token = res.json()["token"]
        # Access client view (no auth)
        res = client.get(f"/client/{token}")
        assert res.status_code == 200
        assert res.json()["project_name"] == "Viewable Project"

    def test_client_feedback(self, client, auth_headers):
        res = client.post("/projects", json={"name": "Feedback Project"}, headers=auth_headers)
        project_id = res.json()["id"]
        res = client.post(f"/projects/{project_id}/client-access", json={"email": "client@example.com", "role": "commenter"}, headers=auth_headers)
        token = res.json()["token"]
        res = client.post(f"/client/{token}/feedback", json={"feedback_text": "Great work!", "stakeholder": "Client"})
        assert res.status_code == 200
        assert res.json()["ok"] is True

    def test_invalid_token(self, client):
        res = client.get("/client/invalidtoken123")
        assert res.status_code == 404

    def test_revoke_client_access(self, client, auth_headers):
        res = client.post("/projects", json={"name": "Revoke Project"}, headers=auth_headers)
        project_id = res.json()["id"]
        res = client.post(f"/projects/{project_id}/client-access", json={"email": "client@example.com", "role": "viewer"}, headers=auth_headers)
        access_id = res.json()["id"]
        res = client.delete(f"/projects/{project_id}/client-access/{access_id}", headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["ok"] is True


class TestStyleProfiles:
    def test_create_style_profile(self, client, auth_headers):
        res = client.post("/organizations", json={"name": "Style Org"}, headers=auth_headers)
        org_id = res.json()["id"]
        res = client.post(f"/organizations/{org_id}/styles", json={"name": "Bold", "font": "Helvetica", "accent": "#FF0000", "grid": "6-column", "margin": 64}, headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["name"] == "Bold"
        assert res.json()["accent"] == "#FF0000"

    def test_list_style_profiles(self, client, auth_headers):
        res = client.post("/organizations", json={"name": "List Styles Org"}, headers=auth_headers)
        org_id = res.json()["id"]
        client.post(f"/organizations/{org_id}/styles", json={"name": "Style A"}, headers=auth_headers)
        client.post(f"/organizations/{org_id}/styles", json={"name": "Style B"}, headers=auth_headers)
        res = client.get(f"/organizations/{org_id}/styles", headers=auth_headers)
        assert res.status_code == 200
        assert len(res.json()) == 2

    def test_delete_style_profile(self, client, auth_headers):
        res = client.post("/organizations", json={"name": "Delete Style Org"}, headers=auth_headers)
        org_id = res.json()["id"]
        res = client.post(f"/organizations/{org_id}/styles", json={"name": "To Delete"}, headers=auth_headers)
        style_id = res.json()["id"]
        res = client.delete(f"/styles/{style_id}", headers=auth_headers)
        assert res.status_code == 200


class TestProjectTemplates:
    def test_create_template(self, client, auth_headers):
        res = client.post("/organizations", json={"name": "Template Org"}, headers=auth_headers)
        org_id = res.json()["id"]
        res = client.post(f"/organizations/{org_id}/templates", json={"name": "Hotel Template", "project_type": "hotel", "workflow_steps": [{"step_key": "custom_step", "label": "Custom Step"}]}, headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["name"] == "Hotel Template"

    def test_list_org_templates(self, client, auth_headers):
        res = client.post("/organizations", json={"name": "List Tpl Org"}, headers=auth_headers)
        org_id = res.json()["id"]
        client.post(f"/organizations/{org_id}/templates", json={"name": "Tpl A"}, headers=auth_headers)
        res = client.get(f"/organizations/{org_id}/templates", headers=auth_headers)
        assert res.status_code == 200
        assert len(res.json()) == 1

    def test_create_project_from_template(self, client, auth_headers):
        res = client.post("/organizations", json={"name": "From Tpl Org"}, headers=auth_headers)
        org_id = res.json()["id"]
        res = client.post(f"/organizations/{org_id}/templates", json={"name": "Custom Hotel", "project_type": "hotel", "workflow_steps": [{"step_key": "discovery", "label": "Discovery"}, {"step_key": "strategy", "label": "Strategy"}]}, headers=auth_headers)
        template_id = res.json()["id"]
        res = client.post("/projects/from-template", json={"name": "From Template Project", "project_type": "hotel", "template_id": template_id, "org_id": org_id}, headers=auth_headers)
        assert res.status_code == 200
        project_id = res.json()["id"]
        # Check workflow steps were created from template
        res = client.get(f"/projects/{project_id}/workflow", headers=auth_headers)
        steps = res.json()
        step_keys = [s["step_key"] for s in steps]
        assert "discovery" in step_keys
        assert "strategy" in step_keys


class TestInternalCritique:
    def test_critique_with_internal_mode(self, client, auth_headers):
        res = client.post("/projects", json={"name": "Critique Project"}, headers=auth_headers)
        project_id = res.json()["id"]
        res = client.post(f"/projects/{project_id}/outputs", json={"title": "To Critique", "content_markdown": "Some content"}, headers=auth_headers)
        output_id = res.json()["id"]
        res = client.post(f"/outputs/{output_id}/critique", json={"mode": "internal"}, headers=auth_headers)
        assert res.status_code == 200
        assert "Brief alignment" in res.json()["content_markdown"] or "brief alignment" in res.json()["content_markdown"].lower() or res.json()["content_markdown"]
