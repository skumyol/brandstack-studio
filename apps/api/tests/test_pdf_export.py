"""PDF content, pagination, embedded fonts, and project access contracts."""
import io
import re
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from pypdf import PdfReader

from app.services.pdf_export import export_pdf


def project(name="Morrow House / 北京"):
    return SimpleNamespace(name=name, project_type="hotel")


def output(content, title="A considered welcome / 鄰里", status="reviewed"):
    return SimpleNamespace(title=title, content_markdown=content, status=status)


def pdf_document(content, **kwargs):
    return PdfReader(io.BytesIO(export_pdf(project(), [output(content, **kwargs)])))


def text(document):
    return "\n".join(page.extract_text() for page in document.pages)


def test_pdf_has_searchable_bilingual_text_embedded_fonts_and_metadata():
    document = pdf_document("# Our promise\n\nA **personal** welcome, with *care*.\n\n繁體中文：鄰里與旅客相遇。\n\n简体中文：让旅客发现本地生活。\n\n1. Listen first\n2. Respond personally", status="draft")
    rendered = text(document)
    for expected in ("Morrow House / 北京", "A considered welcome / 鄰里", "A personal welcome", "繁體中文：鄰里與旅客相遇。", "简体中文：让旅客发现本地生活。", "1. Listen first", "2. Respond personally", "Includes private drafts"):
        assert expected in rendered
    assert "\x00" not in rendered
    assert "**personal**" not in rendered
    assert document.metadata.title == "Morrow House / 北京"
    fonts = [font.get_object() for page in document.pages for font in page["/Resources"]["/Font"].values()]
    for name in ("Charter", "MerriweatherSans", "NotoSansTC"):
        matching = [font for font in fonts if name in font.get("/BaseFont", "")]
        assert matching, name
        assert all("/FontFile2" in font["/FontDescriptor"] for font in matching)


@pytest.mark.parametrize("content,sentinel", [
    (("A considered welcome to the neighbourhood. " * 600) + "FINAL SENTINEL", "FINAL SENTINEL"),
    (("本地文化与好奇心交织，让每位旅客在城市中找到归属。" * 400) + "最終段落", "最終段落"),
    (("Z" * 9000) + " END_SENTINEL", "END_SENTINEL"),
])
def test_long_paragraphs_and_unbroken_text_continue_without_truncation(content, sentinel):
    document = pdf_document(content)
    rendered = text(document)
    assert len(document.pages) > 1
    assert re.sub(r"\s+", "", sentinel) in re.sub(r"\s+", "", rendered)
    assert "\x00" not in rendered
    if content.startswith("Z"):
        assert rendered.count("Z") == 9000
    if content.startswith("本地"):
        assert rendered.count("旅") == content.count("旅")


def test_long_table_cells_split_across_pages_and_headers_repeat():
    long_cell = "A useful reason to believe. " * 450 + "CELL_SENTINEL"
    document = pdf_document(f"| Territory | Explanation |\n|---|---|\n| Local | {long_cell} |\n| Finish | LAST_ROW_SENTINEL |")
    rendered = text(document)
    assert len(document.pages) > 1
    assert "CELL_SENTINEL" in rendered and "LAST_ROW_SENTINEL" in rendered
    assert all("Territory" in page.extract_text() for page in document.pages[1:])


def test_wide_bilingual_tables_use_landscape_and_keep_every_column():
    document = pdf_document("| ID | English | 中文 | Rationale | 理由 | Risk |\n|---|---|---|---|---|---|\n| A | Harbour | 港畔 | Local life | 鄰里生活 | Check / 查核 |")
    assert document.pages[0].mediabox.width > document.pages[0].mediabox.height
    for expected in ("Harbour", "中文", "港畔", "鄰里生活", "查核"):
        assert expected in text(document)


def test_pdf_renders_source_markup_as_text_and_only_creates_safe_link_annotations():
    document = pdf_document('<img src="file:///etc/passwd"/> & <b>literal</b>\n\n[safe](https://example.test/strategy?a=1&b=2) and [unsafe](javascript:alert)\n\n```\n  print("<sample> & literal")\n```')
    rendered = text(document)
    assert '<img src="file:///etc/passwd"/>' in rendered
    assert "<b>literal</b>" in rendered
    assert 'print("<sample> & literal")' in rendered
    links = [item.get_object()["/A"]["/URI"] for page in document.pages for item in page.get("/Annots", []) if "/A" in item.get_object()]
    assert links == ["https://example.test/strategy?a=1&b=2"]


def test_empty_project_and_empty_output_are_downloadable():
    assert "No saved outputs yet." in text(PdfReader(io.BytesIO(export_pdf(project(), []))))
    assert "No written content." in text(pdf_document(""))


def test_pdf_download_includes_all_outputs_and_respects_project_access(client, auth_headers):
    row = client.post("/projects", json={"name": "PDF delivery / 港畔"}, headers=auth_headers).json()
    for title, content in [("Private draft", "PRIVATE_SENTINEL"), ("Shared direction", "SHARED_SENTINEL")]:
        saved = client.post(f"/projects/{row['id']}/outputs", json={"title": title, "content_markdown": content}, headers=auth_headers).json()
        if title == "Shared direction":
            client.patch(f"/outputs/{saved['id']}/status", json={"status": "reviewed"}, headers=auth_headers).raise_for_status()
    response = client.post(f"/projects/{row['id']}/exports/pdf", headers=auth_headers)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert "filename*=UTF-8''" in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF-")
    rendered = text(PdfReader(io.BytesIO(response.content)))
    assert "PRIVATE_SENTINEL" in rendered and "SHARED_SENTINEL" in rendered
    registered = client.post("/auth/register", json={"name": "Other studio", "email": "pdf-other@brandstack.dev", "password": "password123"})
    registered.raise_for_status()
    other = registered.json()
    denied = client.post(f"/projects/{row['id']}/exports/pdf", headers={"Authorization": f"Bearer {other['access_token']}"})
    assert denied.status_code == 404


def test_concurrent_exports_keep_each_projects_text_and_font_subsets_separate():
    names = ["ALPHA export / 鄰里", "BETA export / 简约", "GAMMA export / 港畔"]
    def render(name):
        return text(PdfReader(io.BytesIO(export_pdf(project(name), [output(name)]))))
    with ThreadPoolExecutor(max_workers=3) as workers:
        documents = list(workers.map(render, names))
    for name, document in zip(names, documents):
        assert name in document
        assert "\x00" not in document
        assert all(other not in document for other in names if other != name)
