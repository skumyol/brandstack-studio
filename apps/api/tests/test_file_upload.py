"""Tests for file upload ingestion — source materials with file persistence."""
import io
import os
import tempfile
from pathlib import Path

import pytest
from app.core.config import get_settings


@pytest.fixture
def project_id(client, auth_headers):
    return client.post("/projects", json={"name": "Upload Test"}, headers=auth_headers).json()["id"]


@pytest.fixture
def temp_upload_dir(monkeypatch):
    """Override upload_dir to a temp directory for test isolation."""
    tmp = tempfile.mkdtemp()
    settings = get_settings()
    monkeypatch.setattr(settings, "upload_dir", tmp)
    # Also override on the lru_cache instance
    from app.core.config import Settings
    new_settings = Settings(upload_dir=tmp)
    monkeypatch.setattr("app.services.file_ingestion.get_settings", lambda: new_settings)
    monkeypatch.setattr("app.routers.project_data.get_settings", lambda: new_settings)
    yield tmp
    # Cleanup
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)


class TestUploadSourceMaterial:
    def test_upload_text_file(self, client, auth_headers, project_id, temp_upload_dir):
        content = b"This is a test text file with brand strategy content."
        res = client.post(
            f"/projects/{project_id}/source-materials/upload",
            files={"file": ("test.txt", content, "text/plain")},
            headers=auth_headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["title"] == "test.txt"
        assert data["source_type"] == "text"
        assert data["mime_type"] == "text/plain"
        assert data["file_size"] == len(content)
        assert "test text file" in data["content"]
        assert data["file_path"] != ""

    def test_upload_pdf_file(self, client, auth_headers, project_id, temp_upload_dir):
        # Create a minimal valid PDF
        pdf_content = self._make_simple_pdf("This is extracted PDF text content.")
        res = client.post(
            f"/projects/{project_id}/source-materials/upload",
            files={"file": ("doc.pdf", pdf_content, "application/pdf")},
            headers=auth_headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["source_type"] == "pdf"
        assert data["mime_type"] == "application/pdf"
        assert data["file_size"] > 0
        assert data["file_path"] != ""

    def test_upload_image_file(self, client, auth_headers, project_id, temp_upload_dir):
        # Minimal PNG (1x1 pixel)
        png_bytes = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
            b"\x00\x00\x00\x03\x00\x01\x5c\xcd\xff\x69\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        res = client.post(
            f"/projects/{project_id}/source-materials/upload",
            files={"file": ("photo.png", png_bytes, "image/png")},
            headers=auth_headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["source_type"] == "image"
        assert data["mime_type"] == "image/png"
        assert "[Image file:" in data["content"]

    def test_upload_with_custom_title(self, client, auth_headers, project_id, temp_upload_dir):
        content = b"Custom titled content"
        res = client.post(
            f"/projects/{project_id}/source-materials/upload",
            files={"file": ("report.txt", content, "text/plain")},
            data={"title": "Q3 Brand Report"},
            headers=auth_headers,
        )
        assert res.status_code == 200
        assert res.json()["title"] == "Q3 Brand Report"

    def test_upload_rejects_unsupported_type(self, client, auth_headers, project_id, temp_upload_dir):
        res = client.post(
            f"/projects/{project_id}/source-materials/upload",
            files={"file": ("malware.exe", b"MZ\x90\x00", "application/x-msdownload")},
            headers=auth_headers,
        )
        assert res.status_code == 422
        assert "Unsupported" in res.json()["detail"]

    def test_upload_rejects_empty_file(self, client, auth_headers, project_id, temp_upload_dir):
        res = client.post(
            f"/projects/{project_id}/source-materials/upload",
            files={"file": ("empty.txt", b"", "text/plain")},
            headers=auth_headers,
        )
        assert res.status_code == 422
        assert "Empty" in res.json()["detail"]

    def test_list_includes_uploaded_files(self, client, auth_headers, project_id, temp_upload_dir):
        client.post(
            f"/projects/{project_id}/source-materials/upload",
            files={"file": ("a.txt", b"File A", "text/plain")},
            headers=auth_headers,
        )
        client.post(
            f"/projects/{project_id}/source-materials/upload",
            files={"file": ("b.txt", b"File B", "text/plain")},
            headers=auth_headers,
        )
        res = client.get(f"/projects/{project_id}/source-materials", headers=auth_headers)
        assert res.status_code == 200
        items = res.json()
        assert len(items) >= 2
        titles = [i["title"] for i in items]
        assert "a.txt" in titles
        assert "b.txt" in titles

    def test_delete_removes_file_from_disk(self, client, auth_headers, project_id, temp_upload_dir):
        res = client.post(
            f"/projects/{project_id}/source-materials/upload",
            files={"file": ("to_delete.txt", b"Delete me", "text/plain")},
            headers=auth_headers,
        )
        material_id = res.json()["id"]
        file_path = res.json()["file_path"]
        assert os.path.exists(file_path)

        del_res = client.delete(f"/source-materials/{material_id}", headers=auth_headers)
        assert del_res.status_code == 200
        assert not os.path.exists(file_path)

    def test_download_returns_file(self, client, auth_headers, project_id, temp_upload_dir):
        content = b"Downloadable content here."
        res = client.post(
            f"/projects/{project_id}/source-materials/upload",
            files={"file": ("download.txt", content, "text/plain")},
            headers=auth_headers,
        )
        material_id = res.json()["id"]

        dl = client.get(f"/source-materials/{material_id}/download", headers=auth_headers)
        assert dl.status_code == 200
        assert dl.content == content

    def test_file_persisted_to_disk(self, client, auth_headers, project_id, temp_upload_dir):
        content = b"Persisted file content"
        res = client.post(
            f"/projects/{project_id}/source-materials/upload",
            files={"file": ("persist.txt", content, "text/plain")},
            headers=auth_headers,
        )
        file_path = res.json()["file_path"]
        assert os.path.exists(file_path)
        with open(file_path, "rb") as f:
            assert f.read() == content
        # File should be under the temp upload dir
        assert temp_upload_dir in file_path

    def _make_simple_pdf(self, text: str) -> bytes:
        """Create a minimal valid PDF with extractable text."""
        try:
            from pypdf import PdfWriter
            from pypdf.generic import RectangleObject

            writer = PdfWriter()
            # This is a simplified approach — pypdf doesn't easily create pages from scratch,
            # so we'll create a minimal PDF manually
            pass
        except ImportError:
            pass

        # Minimal PDF with text content
        stream = f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET".encode()
        pdf = (
            b"%PDF-1.4\n"
            b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
            b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
            b"4 0 obj\n<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream\nendobj\n"
            b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
            b"xref\n0 6\n0000000000 65535 f \n"
            b"0000000009 00000 n \n"
            b"0000000058 00000 n \n"
            b"0000000115 00000 n \n"
            b"0000000241 00000 n \n"
            b"0000000316 00000 n \n"
            b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n381\n%%EOF\n"
        )
        return pdf
