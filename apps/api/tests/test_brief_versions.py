"""Tests for brief version history — snapshots on manual edit and auto-extract."""
import pytest
from fastapi.testclient import TestClient


class TestBriefVersionHistory:
    """BriefVersion model snapshots old brief content before updates."""

    def test_manual_edit_creates_version(self, client, auth_headers):
        """PUT /projects/{id}/brief snapshots old version before updating."""
        # Create project
        res = client.post("/projects", json={"name": "Test Brief Versions", "project_type": "hotel"}, headers=auth_headers)
        pid = res.json()["id"]

        # Initial brief save
        client.put(f"/projects/{pid}/brief", json={"content_markdown": "v1 content", "content_json": {}}, headers=auth_headers)

        # Second save — should snapshot v1
        client.put(f"/projects/{pid}/brief", json={"content_markdown": "v2 content", "content_json": {}}, headers=auth_headers)

        # Check versions
        res = client.get(f"/projects/{pid}/brief/versions", headers=auth_headers)
        assert res.status_code == 200
        versions = res.json()
        assert len(versions) >= 1
        v_by_num = {v["version"]: v for v in versions}
        # Brief starts at v1 from project creation. First save increments to v2.
        # Second save snapshots v2. So the snapshot version is 2.
        snap_ver = min(v_by_num.keys())
        assert v_by_num[snap_ver]["content_markdown"] == "v1 content"

    def test_multiple_edits_create_multiple_versions(self, client, auth_headers):
        res = client.post("/projects", json={"name": "Multi Version Brief", "project_type": "hotel"}, headers=auth_headers)
        pid = res.json()["id"]

        for i in range(3):
            client.put(f"/projects/{pid}/brief", json={"content_markdown": f"version {i+1}", "content_json": {}}, headers=auth_headers)

        res = client.get(f"/projects/{pid}/brief/versions", headers=auth_headers)
        versions = res.json()
        # First save: no prior content → no snapshot. Second + third saves snapshot.
        assert len(versions) == 2
        # Descending order: latest snapshot first
        assert versions[0]["version"] > versions[1]["version"]

    def test_no_version_on_empty_brief(self, client, auth_headers):
        """First save of an empty brief should not create a version snapshot."""
        res = client.post("/projects", json={"name": "Empty Brief Test", "project_type": "hotel"}, headers=auth_headers)
        pid = res.json()["id"]

        # First save — no prior content to snapshot
        client.put(f"/projects/{pid}/brief", json={"content_markdown": "first content", "content_json": {}}, headers=auth_headers)

        res = client.get(f"/projects/{pid}/brief/versions", headers=auth_headers)
        assert res.status_code == 200
        assert len(res.json()) == 0  # no versions yet

    def test_brief_version_has_brief_id(self, client, auth_headers):
        res = client.post("/projects", json={"name": "Brief ID Test", "project_type": "hotel"}, headers=auth_headers)
        pid = res.json()["id"]

        client.put(f"/projects/{pid}/brief", json={"content_markdown": "initial", "content_json": {}}, headers=auth_headers)
        client.put(f"/projects/{pid}/brief", json={"content_markdown": "updated", "content_json": {}}, headers=auth_headers)

        brief_res = client.get(f"/projects/{pid}/brief", headers=auth_headers)
        brief_id = brief_res.json()["id"]

        res = client.get(f"/projects/{pid}/brief/versions", headers=auth_headers)
        versions = res.json()
        assert len(versions) >= 1
        assert versions[0]["brief_id"] == brief_id

    def test_versions_ordered_descending(self, client, auth_headers):
        res = client.post("/projects", json={"name": "Order Test", "project_type": "hotel"}, headers=auth_headers)
        pid = res.json()["id"]

        for i in range(4):
            client.put(f"/projects/{pid}/brief", json={"content_markdown": f"v{i+1}", "content_json": {}}, headers=auth_headers)

        res = client.get(f"/projects/{pid}/brief/versions", headers=auth_headers)
        versions = res.json()
        # Should be ordered by version descending
        for i in range(len(versions) - 1):
            assert versions[i]["version"] > versions[i + 1]["version"]

    def test_empty_versions_for_new_project(self, client, auth_headers):
        res = client.post("/projects", json={"name": "No Brief Yet", "project_type": "hotel"}, headers=auth_headers)
        pid = res.json()["id"]

        res = client.get(f"/projects/{pid}/brief/versions", headers=auth_headers)
        assert res.status_code == 200
        assert res.json() == []

    def test_restore_brief_version(self, client, auth_headers):
        res = client.post("/projects", json={"name": "Restore Test", "project_type": "hotel"}, headers=auth_headers)
        pid = res.json()["id"]

        client.put(f"/projects/{pid}/brief", json={"content_markdown": "original content", "content_json": {}}, headers=auth_headers)
        client.put(f"/projects/{pid}/brief", json={"content_markdown": "changed content", "content_json": {}}, headers=auth_headers)

        versions = client.get(f"/projects/{pid}/brief/versions", headers=auth_headers).json()
        snap_ver = min(v["version"] for v in versions)

        res = client.post(f"/projects/{pid}/brief/versions/{snap_ver}/restore", headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["content_markdown"] == "original content"
