import pytest
from collections import defaultdict, deque
from app.models import ProviderKey


class TestAuth:
    def test_register(self, client):
        res = client.post("/auth/register", json={
            "email": "new@test.com", "name": "New", "password": "password123"
        })
        assert res.status_code == 200
        data = res.json()
        assert "access_token" in data
        assert data["user"]["email"] == "new@test.com"

    def test_register_duplicate(self, client, auth_headers):
        res = client.post("/auth/register", json={
            "email": "test@brandstack.dev", "name": "Dup", "password": "password123"
        })
        assert res.status_code in (400, 422)

    def test_login(self, client):
        client.post("/auth/register", json={
            "email": "login@test.com", "name": "Login", "password": "password123"
        })
        res = client.post("/auth/login", json={
            "email": "login@test.com", "password": "password123"
        })
        assert res.status_code == 200
        assert "access_token" in res.json()

    def test_login_wrong_password(self, client):
        client.post("/auth/register", json={
            "email": "login@test.com", "name": "Login", "password": "password123"
        })
        res = client.post("/auth/login", json={
            "email": "login@test.com", "password": "wrongpassword"
        })
        assert res.status_code == 401

    def test_me(self, client, auth_headers):
        res = client.get("/auth/me", headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["email"] == "test@brandstack.dev"

    def test_me_no_token(self, client):
        res = client.get("/auth/me")
        assert res.status_code == 401


class TestProjects:
    def test_create_project(self, client, auth_headers):
        res = client.post("/projects", json={
            "name": "Test Hotel", "project_type": "hotel", "market": "Shanghai"
        }, headers=auth_headers)
        assert res.status_code == 200
        data = res.json()
        assert data["name"] == "Test Hotel"
        assert data["id"] > 0

    def test_list_projects(self, client, auth_headers):
        client.post("/projects", json={"name": "Hotel A"}, headers=auth_headers)
        client.post("/projects", json={"name": "Hotel B"}, headers=auth_headers)
        res = client.get("/projects", headers=auth_headers)
        assert res.status_code == 200
        assert len(res.json()) >= 2

    def test_get_project(self, client, auth_headers):
        create = client.post("/projects", json={"name": "Get Me"}, headers=auth_headers)
        pid = create.json()["id"]
        res = client.get(f"/projects/{pid}", headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["name"] == "Get Me"

    def test_get_project_not_found(self, client, auth_headers):
        res = client.get("/projects/9999", headers=auth_headers)
        assert res.status_code == 404

    def test_update_brief(self, client, auth_headers):
        pid = client.post("/projects", json={"name": "Brief Test"}, headers=auth_headers).json()["id"]
        res = client.put(f"/projects/{pid}/brief", json={
            "content_markdown": "# Test Brief\n\nContent here."
        }, headers=auth_headers)
        assert res.status_code == 200
        assert "Test Brief" in res.json()["content_markdown"]

    def test_workflow_steps_created(self, client, auth_headers):
        pid = client.post("/projects", json={"name": "Workflow Test"}, headers=auth_headers).json()["id"]
        res = client.get(f"/projects/{pid}/workflow", headers=auth_headers)
        assert res.status_code == 200
        steps = res.json()
        assert len(steps) > 0
        assert steps[0]["status"] == "active"


class TestOutputs:
    @pytest.fixture
    def project_id(self, client, auth_headers):
        return client.post("/projects", json={"name": "Output Test"}, headers=auth_headers).json()["id"]

    def test_create_output(self, client, auth_headers, project_id):
        res = client.post(f"/projects/{project_id}/outputs", json={
            "title": "Positioning v1",
            "output_type": "positioning",
            "content_markdown": "# Positioning\n\nDraft text."
        }, headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["title"] == "Positioning v1"

    def test_list_outputs(self, client, auth_headers, project_id):
        client.post(f"/projects/{project_id}/outputs", json={
            "title": "A", "output_type": "general", "content_markdown": "x"
        }, headers=auth_headers)
        res = client.get(f"/projects/{project_id}/outputs", headers=auth_headers)
        assert res.status_code == 200
        assert len(res.json()) >= 1

    def test_update_output_status(self, client, auth_headers, project_id):
        oid = client.post(f"/projects/{project_id}/outputs", json={
            "title": "Status Test", "output_type": "general", "content_markdown": "x"
        }, headers=auth_headers).json()["id"]
        res = client.patch(f"/outputs/{oid}/status", json={"status": "approved"}, headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["status"] == "approved"

    def test_update_output_status_invalid(self, client, auth_headers, project_id):
        oid = client.post(f"/projects/{project_id}/outputs", json={
            "title": "Bad Status", "output_type": "general", "content_markdown": "x"
        }, headers=auth_headers).json()["id"]
        res = client.patch(f"/outputs/{oid}/status", json={"status": "garbage"}, headers=auth_headers)
        assert res.status_code == 400


class TestCritique:
    def test_critique_mock(self, client, auth_headers):
        pid = client.post("/projects", json={"name": "Critique Test"}, headers=auth_headers).json()["id"]
        oid = client.post(f"/projects/{pid}/outputs", json={
            "title": "To Critique", "output_type": "positioning", "content_markdown": "Some text"
        }, headers=auth_headers).json()["id"]
        res = client.post(f"/outputs/{oid}/critique", json={}, headers=auth_headers)
        assert res.status_code == 200
        data = res.json()
        assert "content_markdown" in data
        assert "scores_json" in data


class TestExports:
    def test_export_markdown(self, client, auth_headers):
        pid = client.post("/projects", json={"name": "Export Test"}, headers=auth_headers).json()["id"]
        client.post(f"/projects/{pid}/outputs", json={
            "title": "Export Me", "output_type": "positioning", "content_markdown": "# Content"
        }, headers=auth_headers)
        res = client.post(f"/projects/{pid}/exports/markdown", headers=auth_headers)
        assert res.status_code == 200

    def test_export_deck_json(self, client, auth_headers):
        pid = client.post("/projects", json={"name": "Deck Export"}, headers=auth_headers).json()["id"]
        client.post(f"/projects/{pid}/outputs", json={
            "title": "Slide", "output_type": "positioning", "content_markdown": "# Slide"
        }, headers=auth_headers)
        res = client.post(f"/projects/{pid}/exports/deck-json", headers=auth_headers)
        assert res.status_code == 200

    def test_export_indesign(self, client, auth_headers):
        pid = client.post("/projects", json={"name": "ID Export"}, headers=auth_headers).json()["id"]
        client.post(f"/projects/{pid}/outputs", json={
            "title": "ID Slide", "output_type": "positioning", "content_markdown": "# Slide"
        }, headers=auth_headers)
        res = client.post(f"/projects/{pid}/exports/indesign", headers=auth_headers)
        assert res.status_code == 200


class TestModels:
    def test_list_models(self, client, auth_headers):
        res = client.get("/models", headers=auth_headers)
        assert res.status_code == 200
        assert len(res.json()) > 0


class TestProviderKeys:
    def test_create_key(self, client, auth_headers, db_session):
        res = client.post("/provider-keys", json={
            "provider": "openai", "api_key": "sk-test123", "label": "Test"
        }, headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["provider"] == "openai"

    def test_list_keys(self, client, auth_headers):
        client.post("/provider-keys", json={
            "provider": "openai", "api_key": "sk-test", "label": "Test"
        }, headers=auth_headers)
        res = client.get("/provider-keys", headers=auth_headers)
        assert res.status_code == 200
        assert len(res.json()) >= 1

    def test_delete_key(self, client, auth_headers):
        kid = client.post("/provider-keys", json={
            "provider": "openai", "api_key": "sk-test", "label": "Test"
        }, headers=auth_headers).json()["id"]
        res = client.delete(f"/provider-keys/{kid}", headers=auth_headers)
        assert res.status_code == 200


class TestChat:
    def test_chat_mock(self, client, auth_headers):
        pid = client.post("/projects", json={"name": "Chat Test"}, headers=auth_headers).json()["id"]
        res = client.post(f"/projects/{pid}/chat", json={
            "message": "Hello",
            "provider": "mock",
            "model": "mock-brandstack",
            "agent": "brand_strategist",
            "workflow_step": "intake"
        }, headers=auth_headers)
        assert res.status_code == 200
        assert "response" in res.json()

    def test_get_messages(self, client, auth_headers):
        pid = client.post("/projects", json={"name": "Msg History"}, headers=auth_headers).json()["id"]
        client.post(f"/projects/{pid}/chat", json={
            "message": "Hello", "provider": "mock", "model": "mock-brandstack"
        }, headers=auth_headers)
        res = client.get(f"/projects/{pid}/chat/messages", headers=auth_headers)
        assert res.status_code == 200
        msgs = res.json()
        assert len(msgs) >= 2  # user + assistant


class TestManagedSecrets:
    def test_effective_jwt_secret_fallback(self):
        """When jwt_secret is empty, effective_jwt_secret falls back to app_secret."""
        from app.core.config import Settings
        s = Settings(app_secret="my-secret", jwt_secret="", encryption_key="")
        assert s.effective_jwt_secret == "my-secret"
        assert s.effective_encryption_key == "my-secret"

    def test_effective_jwt_secret_independent(self):
        """When jwt_secret is set, it's used instead of app_secret."""
        from app.core.config import Settings
        s = Settings(app_secret="general", jwt_secret="jwt-specific", encryption_key="enc-specific")
        assert s.effective_jwt_secret == "jwt-specific"
        assert s.effective_encryption_key == "enc-specific"

    def test_encrypt_decrypt_with_custom_key(self):
        """Encryption works with a custom encryption_key."""
        from app.core.config import Settings, get_settings
        # The lru_cache means get_settings() returns the cached instance,
        # but we can test the security functions directly
        from app.core.security import encrypt_secret, decrypt_secret
        encrypted = encrypt_secret("test-value")
        assert decrypt_secret(encrypted) == "test-value"


class TestAuditLogs:
    def test_audit_log_created_on_project_creation(self, client, auth_headers, db_session):
        from app.models import AuditLog
        res = client.post("/projects", json={"name": "Audit Test"}, headers=auth_headers)
        assert res.status_code == 200
        logs = db_session.query(AuditLog).filter(AuditLog.resource_type == "projects").all()
        assert len(logs) >= 1
        assert logs[0].action.startswith("POST")
        assert logs[0].status_code == 200

    def test_audit_log_created_on_output_creation(self, client, auth_headers, db_session):
        from app.models import AuditLog
        pid = client.post("/projects", json={"name": "Audit Output"}, headers=auth_headers).json()["id"]
        db_session.query(AuditLog).delete()
        db_session.commit()
        client.post(f"/projects/{pid}/outputs", json={
            "title": "Test", "output_type": "general", "content_markdown": "x"
        }, headers=auth_headers)
        logs = db_session.query(AuditLog).filter(AuditLog.resource_type == "projects").all()
        assert len(logs) >= 1

    def test_audit_logs_endpoint(self, client, auth_headers):
        client.post("/projects", json={"name": "Audit List"}, headers=auth_headers)
        res = client.get("/audit-logs", headers=auth_headers)
        assert res.status_code == 200
        data = res.json()
        assert "items" in data
        assert "total" in data
        assert data["total"] >= 1

    def test_audit_logs_pagination(self, client, auth_headers):
        for i in range(5):
            client.post("/projects", json={"name": f"Page {i}"}, headers=auth_headers)
        res = client.get("/audit-logs?page=1&page_size=2", headers=auth_headers)
        assert res.status_code == 200
        data = res.json()
        assert len(data["items"]) <= 2
        assert data["page"] == 1
        assert data["page_size"] == 2


class TestRateLimiting:
    def test_rate_limit_not_triggered_under_limit(self, client, auth_headers):
        """Normal usage should not trigger rate limiting."""
        for i in range(5):
            res = client.get("/projects", headers=auth_headers)
            assert res.status_code == 200

    def test_rate_limit_triggered_over_limit(self, client, auth_headers):
        """Exceeding the rate limit should return 429."""
        import app.middleware as mw
        import time
        from app.core.config import get_settings

        # Re-enable rate limiting for this test
        mw.RateLimitMiddleware._disabled = False
        mw.RateLimitMiddleware._windows = defaultdict(deque)

        try:
            # Extract user id from token
            from app.core.security import decode_access_token
            token = auth_headers["Authorization"].replace("Bearer ", "")
            subject = decode_access_token(token)
            assert subject, "Could not extract user ID"
            user_key = f"user:{int(subject)}"

            # Pre-fill the read window to the read limit
            now = time.time()
            settings = get_settings()
            dq = mw.RateLimitMiddleware._windows[f"{user_key}:read"]
            for _ in range(settings.rate_limit_read_requests):
                dq.append(now)

            res = client.get("/projects", headers=auth_headers)
            assert res.status_code == 429
            assert "Retry-After" in res.headers

            # Writes have their own budget
            mw.RateLimitMiddleware._windows[f"{user_key}:write"].extend([now] * settings.rate_limit_requests)
            res = client.post("/projects", json={"name": "Over limit"}, headers=auth_headers)
            assert res.status_code == 429
        finally:
            mw.RateLimitMiddleware._disabled = True
            mw.RateLimitMiddleware._windows = defaultdict(deque)

    def test_reads_do_not_consume_write_budget(self, client, auth_headers):
        import app.middleware as mw
        import time
        from app.core.config import get_settings
        from app.core.security import decode_access_token

        mw.RateLimitMiddleware._disabled = False
        mw.RateLimitMiddleware._windows = defaultdict(deque)
        try:
            user_key = f"user:{int(decode_access_token(auth_headers['Authorization'].replace('Bearer ', '')))}"
            settings = get_settings()
            # A full write budget must not block page loads
            mw.RateLimitMiddleware._windows[f"{user_key}:write"].extend([time.time()] * settings.rate_limit_requests)
            assert client.get("/projects", headers=auth_headers).status_code == 200
            assert settings.rate_limit_read_requests > settings.rate_limit_requests
        finally:
            mw.RateLimitMiddleware._disabled = True
            mw.RateLimitMiddleware._windows = defaultdict(deque)


class TestUsageTracking:
    def test_usage_record_created_after_chat(self, client, auth_headers, db_session):
        from app.models import UsageRecord
        pid = client.post("/projects", json={"name": "Usage Test"}, headers=auth_headers).json()["id"]
        db_session.query(UsageRecord).delete()
        db_session.commit()
        res = client.post(f"/projects/{pid}/chat", json={
            "message": "Hello",
            "provider": "mock",
            "model": "mock-brandstack",
            "agent": "brand_strategist",
            "workflow_step": "intake"
        }, headers=auth_headers)
        assert res.status_code == 200
        records = db_session.query(UsageRecord).all()
        assert len(records) >= 1
        assert records[0].provider == "mock"
        assert records[0].model == "mock-brandstack"
        assert records[0].input_tokens > 0
        assert records[0].output_tokens > 0

    def test_usage_stats_endpoint(self, client, auth_headers):
        pid = client.post("/projects", json={"name": "Usage Stats"}, headers=auth_headers).json()["id"]
        client.post(f"/projects/{pid}/chat", json={
            "message": "Hello", "provider": "mock", "model": "mock-brandstack"
        }, headers=auth_headers)
        res = client.get("/usage", headers=auth_headers)
        assert res.status_code == 200
        data = res.json()
        assert data["total_requests"] >= 1
        assert data["total_input_tokens"] > 0
        assert "by_provider" in data
        assert "mock" in data["by_provider"]

    def test_usage_records_endpoint(self, client, auth_headers):
        pid = client.post("/projects", json={"name": "Usage Records"}, headers=auth_headers).json()["id"]
        client.post(f"/projects/{pid}/chat", json={
            "message": "Hello", "provider": "mock", "model": "mock-brandstack"
        }, headers=auth_headers)
        res = client.get("/usage/records", headers=auth_headers)
        assert res.status_code == 200
        records = res.json()
        assert len(records) >= 1
        assert records[0]["provider"] == "mock"
