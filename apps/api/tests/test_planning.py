"""Parallel workflow steps, step planning, the My work feed, and internal output comments."""
from datetime import date, timedelta

from app.models import FeedbackItem


def _project(client, headers, name="Harbourline"):
    res = client.post("/projects", headers=headers, json={"name": name, "project_type": "hotel"})
    assert res.status_code in (200, 201), res.text
    return res.json()["id"]


def _steps(client, headers, pid):
    return {s["step_key"]: s for s in client.get(f"/projects/{pid}/workflow", headers=headers).json()}


class TestParallelSteps:
    def test_later_step_can_start_early(self, client, auth_headers):
        pid = _project(client, auth_headers)
        res = client.patch(f"/projects/{pid}/workflow/naming", headers=auth_headers, json={"status": "active"})
        assert res.status_code == 200, res.text
        steps = {s["step_key"]: s["status"] for s in res.json()}
        assert steps["intake"] == "active"          # main focus unchanged
        assert steps["naming"] == "in_progress"     # started in parallel
        assert steps["positioning"] == "blocked"    # untouched steps stay upcoming

    def test_in_progress_survives_completing_current_step(self, client, auth_headers):
        pid = _project(client, auth_headers)
        client.patch(f"/projects/{pid}/workflow/naming", headers=auth_headers, json={"status": "active"})
        client.patch(f"/projects/{pid}/workflow/intake", headers=auth_headers, json={"status": "skipped"})
        steps = _steps(client, auth_headers, pid)
        assert steps["context_analysis"]["status"] == "active"
        assert steps["naming"]["status"] == "in_progress"

    def test_reopening_earlier_step_does_not_relock_current(self, client, auth_headers):
        pid = _project(client, auth_headers)
        client.patch(f"/projects/{pid}/workflow/intake", headers=auth_headers, json={"status": "skipped"})
        client.patch(f"/projects/{pid}/workflow/intake", headers=auth_headers, json={"status": "active"})
        steps = _steps(client, auth_headers, pid)
        assert steps["intake"]["status"] == "active"
        assert steps["context_analysis"]["status"] == "in_progress"


class TestStepPlanning:
    def test_assign_owner_and_due_date(self, client, auth_headers, auth_token):
        _, user_id = auth_token
        pid = _project(client, auth_headers)
        members = client.get(f"/projects/{pid}/members", headers=auth_headers).json()
        assert [m["id"] for m in members] == [user_id]
        res = client.patch(f"/projects/{pid}/workflow/positioning/plan", headers=auth_headers,
                           json={"assignee_id": user_id, "due_date": "2026-12-01"})
        assert res.status_code == 200, res.text
        step = next(s for s in res.json() if s["step_key"] == "positioning")
        assert step["assignee_id"] == user_id and step["due_date"] == "2026-12-01"
        assert step["assignee_name"] == "Test User"

    def test_partial_update_and_clear(self, client, auth_headers, auth_token):
        _, user_id = auth_token
        pid = _project(client, auth_headers)
        client.patch(f"/projects/{pid}/workflow/naming/plan", headers=auth_headers,
                     json={"assignee_id": user_id, "due_date": "2026-12-01"})
        res = client.patch(f"/projects/{pid}/workflow/naming/plan", headers=auth_headers, json={"due_date": None})
        step = next(s for s in res.json() if s["step_key"] == "naming")
        assert step["assignee_id"] == user_id and step["due_date"] == ""

    def test_rejects_bad_date_and_outsider(self, client, auth_headers):
        pid = _project(client, auth_headers)
        assert client.patch(f"/projects/{pid}/workflow/naming/plan", headers=auth_headers,
                            json={"due_date": "next friday"}).status_code == 422
        assert client.patch(f"/projects/{pid}/workflow/naming/plan", headers=auth_headers,
                            json={"assignee_id": 99999}).status_code == 422


class TestMyWork:
    def test_overdue_and_mine_first(self, client, auth_headers, auth_token, db_session):
        _, user_id = auth_token
        pid = _project(client, auth_headers)
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        client.patch(f"/projects/{pid}/workflow/naming/plan", headers=auth_headers,
                     json={"assignee_id": user_id, "due_date": yesterday})
        db_session.add(FeedbackItem(project_id=pid, stakeholder="Client", feedback_text="Love route B", status="open"))
        db_session.commit()
        data = client.get("/work", headers=auth_headers).json()
        first = data["steps"][0]
        assert first["step_key"] == "naming" and first["overdue"] and first["mine"]
        assert data["feedback"] == [{"project_id": pid, "project_name": "Harbourline", "open": 1,
                                     "latest_at": data["feedback"][0]["latest_at"]}]

    def test_empty_for_new_user(self, client, auth_headers):
        data = client.get("/work", headers=auth_headers).json()
        assert data["steps"] == [] and data["feedback"] == []


class TestOutputComments:
    def test_add_list_delete(self, client, auth_headers):
        pid = _project(client, auth_headers)
        oid = client.post(f"/projects/{pid}/outputs", headers=auth_headers,
                          json={"title": "Positioning", "output_type": "positioning", "content_markdown": "# P"}).json()["id"]
        res = client.post(f"/projects/{pid}/outputs/{oid}/comments", headers=auth_headers, json={"body": "Route B needs proof"})
        assert res.status_code == 200, res.text
        comment = res.json()
        assert comment["author"] == "Test User"
        listed = client.get(f"/projects/{pid}/outputs/{oid}/comments", headers=auth_headers).json()
        assert [c["body"] for c in listed] == ["Route B needs proof"]
        assert client.delete(f"/projects/{pid}/outputs/{oid}/comments/{comment['id']}", headers=auth_headers).status_code == 200
        assert client.get(f"/projects/{pid}/outputs/{oid}/comments", headers=auth_headers).json() == []

    def test_blank_comment_rejected(self, client, auth_headers):
        pid = _project(client, auth_headers)
        oid = client.post(f"/projects/{pid}/outputs", headers=auth_headers,
                          json={"title": "P", "output_type": "positioning", "content_markdown": "# P"}).json()["id"]
        assert client.post(f"/projects/{pid}/outputs/{oid}/comments", headers=auth_headers, json={"body": "   "}).status_code == 422

    def test_comment_on_other_projects_output_404(self, client, auth_headers):
        pid = _project(client, auth_headers)
        other = _project(client, auth_headers, "Other")
        oid = client.post(f"/projects/{other}/outputs", headers=auth_headers,
                          json={"title": "P", "output_type": "positioning", "content_markdown": "# P"}).json()["id"]
        assert client.get(f"/projects/{pid}/outputs/{oid}/comments", headers=auth_headers).status_code == 404


def _png_bytes(size=32):
    import struct, zlib
    raw = b"".join(b"\x00" + bytes((27, 58, 92)) * size for _ in range(size))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


class TestBoardAnalysis:
    def _upload(self, client, headers, pid):
        res = client.post(f"/projects/{pid}/source-materials/upload", headers=headers,
                          files={"file": ("lobby.png", _png_bytes(), "image/png")})
        assert res.status_code == 200, res.text

    def test_needs_images(self, client, auth_headers):
        pid = _project(client, auth_headers)
        res = client.post(f"/projects/{pid}/source-materials/board-analysis", headers=auth_headers)
        assert res.status_code == 422 and "image" in res.json()["detail"].lower()

    def test_needs_openrouter_key(self, client, auth_headers):
        pid = _project(client, auth_headers)
        self._upload(client, auth_headers, pid)
        res = client.post(f"/projects/{pid}/source-materials/board-analysis", headers=auth_headers)
        assert res.status_code == 422 and "OpenRouter" in res.json()["detail"]

    def test_sends_images_to_qwen_vision_model(self, client, auth_headers, monkeypatch):
        from app.core.config import get_settings
        from app.services.model_router import ModelRouter
        pid = _project(client, auth_headers)
        self._upload(client, auth_headers, pid)
        calls = {}

        async def fake_complete(self, provider, model, messages, **kwargs):
            calls.update(provider=provider, model=model, messages=messages)
            return "# Moodboard read\n\n## Palette\n| Colour | HEX |\n|---|---|\n| Navy | #1B3A5C |"

        monkeypatch.setattr(ModelRouter, "_get_all_keys", lambda self: {"openrouter": "test-key"})
        monkeypatch.setattr(ModelRouter, "complete", fake_complete)
        res = client.post(f"/projects/{pid}/source-materials/board-analysis", headers=auth_headers)
        assert res.status_code == 200, res.text
        assert res.json()["images"] == ["lobby.png"]
        assert calls["provider"] == "openrouter" and calls["model"] == get_settings().openrouter_vision_model
        parts = calls["messages"][0]["content"]
        assert any(p["type"] == "image_url" and p["image_url"]["url"].startswith("data:image/png;base64,") for p in parts)
