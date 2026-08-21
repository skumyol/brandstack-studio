import io
import pytest
from app.models import ProviderKey


class TestCookieAuth:
    def test_login_sets_cookie(self, client):
        client.post("/auth/register", json={
            "email": "cookie@test.com", "name": "Cookie", "password": "password123"
        })
        res = client.post("/auth/login", json={
            "email": "cookie@test.com", "password": "password123"
        })
        assert res.status_code == 200
        cookies = res.cookies
        assert "brandstack_token" in cookies
        assert cookies["brandstack_token"]

    def test_logout_clears_cookie(self, client):
        client.post("/auth/register", json={
            "email": "logout@test.com", "name": "Logout", "password": "password123"
        })
        client.post("/auth/login", json={
            "email": "logout@test.com", "password": "password123"
        })
        res = client.post("/auth/logout")
        assert res.status_code == 200
        assert res.json()["ok"] is True

    def test_me_with_cookie(self, client):
        client.post("/auth/register", json={
            "email": "cookieme@test.com", "name": "CookieMe", "password": "password123"
        })
        res = client.post("/auth/login", json={
            "email": "cookieme@test.com", "password": "password123"
        })
        me = client.get("/auth/me")
        assert me.status_code == 200
        assert me.json()["email"] == "cookieme@test.com"


class TestProjectTypes:
    def test_hotel_workflow_steps(self, client, auth_headers):
        pid = client.post("/projects", json={
            "name": "Hotel", "project_type": "hotel"
        }, headers=auth_headers).json()["id"]
        steps = client.get(f"/projects/{pid}/workflow", headers=auth_headers).json()
        labels = [s["label"] for s in steps]
        assert "Guest Experience Blueprint" in labels

    def test_retail_workflow_steps(self, client, auth_headers):
        pid = client.post("/projects", json={
            "name": "Retail", "project_type": "retail"
        }, headers=auth_headers).json()["id"]
        steps = client.get(f"/projects/{pid}/workflow", headers=auth_headers).json()
        labels = [s["label"] for s in steps]
        assert "Customer Journey Blueprint" in labels

    def test_place_workflow_steps(self, client, auth_headers):
        pid = client.post("/projects", json={
            "name": "Place", "project_type": "place"
        }, headers=auth_headers).json()["id"]
        steps = client.get(f"/projects/{pid}/workflow", headers=auth_headers).json()
        labels = [s["label"] for s in steps]
        assert "Place Experience Blueprint" in labels

    def test_brief_template_hotel(self, client, auth_headers):
        pid = client.post("/projects", json={
            "name": "Brief Hotel", "project_type": "hotel"
        }, headers=auth_headers).json()["id"]
        res = client.get(f"/projects/{pid}/brief-template", headers=auth_headers)
        assert res.status_code == 200
        assert "Hotel" in res.json()["template"]

    def test_brief_template_retail(self, client, auth_headers):
        pid = client.post("/projects", json={
            "name": "Brief Retail", "project_type": "retail"
        }, headers=auth_headers).json()["id"]
        res = client.get(f"/projects/{pid}/brief-template", headers=auth_headers)
        assert res.status_code == 200
        assert "Retail" in res.json()["template"]

    def test_next_step(self, client, auth_headers):
        pid = client.post("/projects", json={
            "name": "NextStep", "project_type": "hotel"
        }, headers=auth_headers).json()["id"]
        res = client.get(f"/projects/{pid}/next-step", headers=auth_headers)
        assert res.status_code == 200
        data = res.json()
        assert data["step_key"] == "intake"
        assert "suggestion" in data


class TestOutputVersioning:
    @pytest.fixture
    def project_id(self, client, auth_headers):
        return client.post("/projects", json={"name": "Version Test"}, headers=auth_headers).json()["id"]

    def test_edit_creates_version(self, client, auth_headers, project_id):
        oid = client.post(f"/projects/{project_id}/outputs", json={
            "title": "V1", "output_type": "positioning", "content_markdown": "Original"
        }, headers=auth_headers).json()["id"]
        res = client.put(f"/outputs/{oid}", json={
            "title": "V1 Edit", "content_markdown": "Updated", "content_json": {}
        }, headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["version"] == 2
        assert res.json()["content_markdown"] == "Updated"

    def test_version_history(self, client, auth_headers, project_id):
        oid = client.post(f"/projects/{project_id}/outputs", json={
            "title": "Hist", "output_type": "general", "content_markdown": "V0"
        }, headers=auth_headers).json()["id"]
        client.put(f"/outputs/{oid}", json={
            "title": "Hist", "content_markdown": "V1", "content_json": {}
        }, headers=auth_headers)
        client.put(f"/outputs/{oid}", json={
            "title": "Hist", "content_markdown": "V2", "content_json": {}
        }, headers=auth_headers)
        res = client.get(f"/outputs/{oid}/versions", headers=auth_headers)
        assert res.status_code == 200
        versions = res.json()
        assert len(versions) >= 2
        assert versions[0]["version"] >= versions[1]["version"]


class TestProjectData:
    @pytest.fixture
    def project_id(self, client, auth_headers):
        return client.post("/projects", json={"name": "Data Test"}, headers=auth_headers).json()["id"]

    def test_create_source_material(self, client, auth_headers, project_id):
        res = client.post(f"/projects/{project_id}/source-materials", json={
            "material_type": "brief", "title": "Client Brief", "content": "Some content"
        }, headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["title"] == "Client Brief"

    def test_list_source_materials(self, client, auth_headers, project_id):
        client.post(f"/projects/{project_id}/source-materials", json={
            "material_type": "research", "title": "R1", "content": "x"
        }, headers=auth_headers)
        res = client.get(f"/projects/{project_id}/source-materials", headers=auth_headers)
        assert res.status_code == 200
        assert len(res.json()) >= 1

    def test_create_feedback(self, client, auth_headers, project_id):
        res = client.post(f"/projects/{project_id}/feedback", json={
            "stakeholder": "Client", "feedback_text": "Too generic"
        }, headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["stakeholder"] == "Client"

    def test_update_feedback_status(self, client, auth_headers, project_id):
        fid = client.post(f"/projects/{project_id}/feedback", json={
            "stakeholder": "Client", "feedback_text": "Love it"
        }, headers=auth_headers).json()["id"]
        res = client.patch(f"/feedback/{fid}", json={
            "status": "addressed"
        }, headers=auth_headers)
        assert res.status_code == 200
        assert res.json()["status"] == "addressed"

    def test_create_decision(self, client, auth_headers, project_id):
        res = client.post(f"/projects/{project_id}/decisions", json={
            "decision": "Go with Route A", "rationale": "Stronger market fit"
        }, headers=auth_headers)
        assert res.status_code == 200
        assert "Go with Route A" in res.json()["decision"]

    def test_list_decisions(self, client, auth_headers, project_id):
        client.post(f"/projects/{project_id}/decisions", json={
            "decision": "D1", "rationale": "R1"
        }, headers=auth_headers)
        res = client.get(f"/projects/{project_id}/decisions", headers=auth_headers)
        assert res.status_code == 200
        assert len(res.json()) >= 1

    def test_list_export_jobs(self, client, auth_headers, project_id):
        res = client.get(f"/projects/{project_id}/export-jobs", headers=auth_headers)
        assert res.status_code == 200
        assert isinstance(res.json(), list)


class TestDocxExport:
    def test_export_docx(self, client, auth_headers):
        pid = client.post("/projects", json={"name": "DOCX Test"}, headers=auth_headers).json()["id"]
        client.post(f"/projects/{pid}/outputs", json={
            "title": "DOCX Content", "output_type": "positioning", "content_markdown": "# Test"
        }, headers=auth_headers)
        res = client.post(f"/projects/{pid}/exports/docx", headers=auth_headers)
        assert res.status_code == 200
        assert "wordprocessingml.document" in res.headers.get("content-type", "")
        assert len(res.content) > 0


class TestPptxExport:
    def test_export_pptx(self, client, auth_headers):
        pid = client.post("/projects", json={"name": "PPTX Test"}, headers=auth_headers).json()["id"]
        client.post(f"/projects/{pid}/outputs", json={
            "title": "Slide 1", "output_type": "positioning", "content_markdown": "# Test Content\n\nBody text here"
        }, headers=auth_headers)
        res = client.post(f"/projects/{pid}/exports/pptx?template=strategy_deck&visual_style=editorial_minimal", headers=auth_headers)
        assert res.status_code == 200
        assert "presentationml.presentation" in res.headers.get("content-type", "")
        assert len(res.content) > 0

        # Verify it's a valid PPTX (ZIP) with required parts
        import zipfile
        buf = io.BytesIO(res.content)
        with zipfile.ZipFile(buf, "r") as zf:
            names = zf.namelist()
            assert "[Content_Types].xml" in names
            assert any(n.startswith("ppt/slides/slide") for n in names)
            assert any(n.startswith("ppt/presentation.xml") for n in names)


class TestIDMLExport:
    def test_idml_generates_valid_zip(self):
        import zipfile
        from app.services.idml_export import export_idml, MIMETYPE

        deck = {
            "document_type": "brand_strategy_deck",
            "project": "Test Project",
            "page_size": "16:9",
            "style": {"template": "strategy_deck", "visual_style": "editorial_minimal",
                      "grid": "12-column", "margin": 48, "font": "Georgia", "accent": "#1a1a1a"},
            "slides": [
                {"id": "slide_01", "type": "cover", "title": "Cover Title", "subtitle": "Subtitle"},
                {"id": "slide_02", "type": "positioning", "title": "Slide 2", "body": "Body text here"},
                {"id": "slide_03", "type": "closing", "title": "Next Steps", "body": "Closing body"},
            ],
        }
        content = export_idml(deck)
        assert len(content) > 0

        buf = io.BytesIO(content)
        with zipfile.ZipFile(buf, "r") as zf:
            names = zf.namelist()

            # mimetype must be first entry
            assert names[0] == "mimetype"
            # mimetype must be uncompressed
            assert zf.getinfo("mimetype").compress_type == zipfile.ZIP_STORED
            # mimetype content
            assert zf.read("mimetype").decode() == MIMETYPE

            # Required files
            required = [
                "mimetype",
                "META-INF/container.xml",
                "META-INF/metadata.xml",
                "designmap.xml",
                "Resources/Fonts.xml",
                "Resources/Styles.xml",
                "Resources/Graphic.xml",
                "Resources/Preferences.xml",
                "MasterSpreads/MasterSpread_ub4.xml",
                "XML/Tags.xml",
                "XML/BackingStory.xml",
            ]
            for req in required:
                assert req in names, f"Missing required file: {req}"

            # 3 slides → 3 spreads + 9 stories
            spread_files = [n for n in names if n.startswith("Spreads/Spread_")]
            story_files = [n for n in names if n.startswith("Stories/Story_")]
            assert len(spread_files) == 3
            assert len(story_files) == 9

            # designmap references all spreads and stories
            designmap = zf.read("designmap.xml").decode()
            for sf in spread_files:
                assert sf in designmap, f"designmap missing spread ref: {sf}"
            for stf in story_files:
                assert stf in designmap, f"designmap missing story ref: {stf}"

    def test_idml_endpoint(self, client, auth_headers):
        pid = client.post("/projects", json={"name": "IDML Test"}, headers=auth_headers).json()["id"]
        client.post(f"/projects/{pid}/outputs", json={
            "title": "Slide 1", "output_type": "positioning", "content_markdown": "# Test Content"
        }, headers=auth_headers)
        res = client.post(f"/projects/{pid}/exports/idml?template=strategy_deck&visual_style=editorial_minimal", headers=auth_headers)
        assert res.status_code == 200
        assert "indesign-idml-package" in res.headers.get("content-type", "")
        assert len(res.content) > 0

        import zipfile
        buf = io.BytesIO(res.content)
        with zipfile.ZipFile(buf, "r") as zf:
            assert zf.namelist()[0] == "mimetype"
            assert zf.read("mimetype").decode() == "application/vnd.adobe-indesign-idml-package"


class TestDeckValidation:
    def test_deck_json_has_style(self, client, auth_headers):
        pid = client.post("/projects", json={"name": "Style Test"}, headers=auth_headers).json()["id"]
        client.post(f"/projects/{pid}/outputs", json={
            "title": "S1", "output_type": "positioning", "content_markdown": "# Slide"
        }, headers=auth_headers)
        res = client.post(f"/projects/{pid}/exports/deck-json?template=strategy_deck&visual_style=luxury_classic", headers=auth_headers)
        assert res.status_code == 200
        deck = res.json()
        assert deck["style"]["visual_style"] == "luxury_classic"
        assert deck["style"]["template"] == "strategy_deck"

    def test_deck_json_no_validation_errors(self, client, auth_headers):
        pid = client.post("/projects", json={"name": "Valid Deck"}, headers=auth_headers).json()["id"]
        client.post(f"/projects/{pid}/outputs", json={
            "title": "V1", "output_type": "positioning", "content_markdown": "# Slide"
        }, headers=auth_headers)
        res = client.post(f"/projects/{pid}/exports/deck-json", headers=auth_headers)
        assert res.status_code == 200
        deck = res.json()
        assert "_validation_errors" not in deck


class TestCritiqueValidation:
    def test_critique_scores_parsed(self, client, auth_headers):
        pid = client.post("/projects", json={"name": "Crit Val"}, headers=auth_headers).json()["id"]
        oid = client.post(f"/projects/{pid}/outputs", json={
            "title": "CV", "output_type": "positioning", "content_markdown": "Some text"
        }, headers=auth_headers).json()["id"]
        res = client.post(f"/outputs/{oid}/critique", json={}, headers=auth_headers)
        assert res.status_code == 200
        import json
        scores = json.loads(res.json()["scores_json"])
        assert isinstance(scores, dict)


class TestLangGraphWorkflow:
    """Test the LangGraph workflow graph integration."""

    def test_graph_compiles(self):
        from app.services.workflow_graph import build_workflow_graph
        graph = build_workflow_graph()
        nodes = list(graph.get_graph().nodes.keys())
        assert "retrieve_context" in nodes
        assert "save_user_message" in nodes
        assert "chat" in nodes
        assert "intake_post" in nodes

    def test_graph_state_type(self):
        from app.services.graph_state import GraphState
        # Verify GraphState is a TypedDict with expected fields
        annotations = GraphState.__annotations__
        assert "project_id" in annotations
        assert "workflow_step" in annotations
        assert "user_message" in annotations
        assert "response" in annotations
        assert "brief_updated" in annotations
        assert "messages" in annotations

    def test_chat_stream_uses_graph(self, client, auth_headers):
        """Verify the /stream endpoint still works with the graph backend."""
        pid = client.post("/projects", json={"name": "Graph Test"}, headers=auth_headers).json()["id"]
        # Use mock provider to avoid needing real API keys
        res = client.post(f"/projects/{pid}/chat/stream", json={
            "message": "Hello from test",
            "provider": "mock",
            "model": "mock-brandstack",
            "agent": "brand_strategist",
            "workflow_step": "intake",
            "thread_id": 0,
        }, headers=auth_headers)
        assert res.status_code == 200
        assert "text/event-stream" in res.headers.get("content-type", "")
