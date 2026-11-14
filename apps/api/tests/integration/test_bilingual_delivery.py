"""Paid bilingual smoke check through chat, persistence and every export.

Run explicitly with -m integration. Language presence and content transport are
automated checks; native-speaker quality and native InDesign layout need review.
"""
import io
import base64
import json
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from docx import Document
from pptx import Presentation

from app.models import ChatMessage, UsageRecord
from tests.integration.conftest import _AVAILABLE_PROVIDERS, get_first_available_provider

pytestmark = [pytest.mark.integration, pytest.mark.skipif(
    not _AVAILABLE_PROVIDERS, reason="A real provider key is required",
)]


def test_bilingual_chat_survives_save_and_all_exports(client, auth_headers, project_with_brief, db_session, tmp_path):
    provider, model, _ = get_first_available_provider()
    if 'openrouter' in _AVAILABLE_PROVIDERS:
        from app.core.config import get_settings
        provider, model = 'openrouter', get_settings().openrouter_vision_model
    pid = project_with_brief.id
    response = client.post(f"/projects/{pid}/chat/stream", headers=auth_headers, json={
        "message": (
            "For this Shanghai hotel, write two concise naming candidates in English and Traditional Chinese. "
            "Use a Markdown table with columns ID, English name, 繁體中文名稱, English rationale, 中文理由, "
            "Mandarin pronunciation risk / 普通話發音風險. Use IDs BS-A and BS-B. "
            "Include both languages in each row, do not invent trademark clearance. Under 250 words."
        ),
        "provider": provider, "model": model, "agent": "naming_director", "workflow_step": "naming",
    })
    assert response.status_code == 200
    event = ""
    chunks = []
    done = None
    for line in response.text.splitlines():
        if line.startswith("event: "):
            event = line[7:]
        elif line.startswith("data: "):
            data = json.loads(line[6:])
            assert event != "error", data
            if event == "chunk":
                chunks.append(data["text"])
            if event == "regenerate":
                chunks = []  # revised answer replaces the first draft
            if event == "done":
                done = data
    assert chunks and done
    content = done["full_response"]
    assert content == "".join(chunks)
    assert "All providers failed" not in content
    # Both candidate rows must carry English and Chinese, rather than a token
    # Chinese heading on an otherwise English deliverable.
    for candidate in ("BS-A", "BS-B"):
        row = next((line for line in content.splitlines() if candidate in line and "|" in line), "")
        assert re.search(r"[\u4e00-\u9fff]{2,}", row), row
        assert re.search(r"[A-Za-z]{3,}", row), row
    assert "\ufffd" not in content
    assert db_session.query(ChatMessage).filter_by(project_id=pid, role="assistant").first().content == content
    records = db_session.query(UsageRecord).filter_by(project_id=pid, workflow_step="naming").all()
    assert records and all(r.provider in _AVAILABLE_PROVIDERS and r.output_tokens > 0 for r in records)

    saved = client.post(f"/projects/{pid}/outputs", headers=auth_headers, json={
        "title": "命名方向 / Naming", "output_type": "naming", "content_markdown": content,
    })
    assert saved.status_code == 200
    for format in ("markdown", "deck-json", "docx", "pptx", "idml", "indesign", "pdf"):
        exported = client.post(f"/projects/{pid}/exports/{format}", headers=auth_headers)
        assert exported.status_code == 200
        (tmp_path / f"bilingual.{format}").write_bytes(exported.content)
        if format == "docx":
            doc = Document(io.BytesIO(exported.content))
            text = "\n".join(p.text for p in doc.paragraphs) + "\n".join(c.text for t in doc.tables for r in t.rows for c in r.cells)
        elif format == "pdf":
            from pypdf import PdfReader
            text = "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(exported.content)).pages)
        elif format == "pptx":
            deck = Presentation(io.BytesIO(exported.content))
            text = "\n".join(shape.text for slide in deck.slides for shape in slide.shapes if shape.has_text_frame)
        elif format == "idml":
            with ZipFile(io.BytesIO(exported.content)) as archive:
                text = "\n".join("".join(ET.fromstring(archive.read(n)).itertext()) for n in archive.namelist() if n.startswith("Stories/"))
        elif format == "indesign":
            # JS string literals are ASCII escaped for safe script execution.
            text = "\n".join(json.loads(literal) for literal in re.findall(r'"(?:[^"\\]|\\.)*"', exported.text))
        else:
            text = json.dumps(exported.json(), ensure_ascii=False) if format == "deck-json" else exported.text
        assert "BS-A" in text and "BS-B" in text, format
        assert re.search(r"[\u4e00-\u9fff]{2,}", text), format
    # pytest retains this directory for native-speaker/native-app review.
    print(f"Bilingual export artifacts: {tmp_path}")


@pytest.mark.skipif('openrouter' not in _AVAILABLE_PROVIDERS, reason='An OpenRouter key is required')
def test_auto_image_chat_uses_qwen_and_understands_the_image(client, auth_headers, project_with_brief, db_session):
    from PIL import Image
    from app.core.config import get_settings

    image = io.BytesIO()
    Image.new('RGB', (64, 64), (255, 0, 0)).save(image, format='PNG')
    response = client.post(f'/projects/{project_with_brief.id}/chat/multimodal/stream', headers=auth_headers, json={
        'message': 'What solid colour fills this square? Answer in English and Chinese in one short line.',
        'workflow_step': 'client_review',
        'attachments': [{'type': 'image', 'mime_type': 'image/png', 'data': base64.b64encode(image.getvalue()).decode()}],
    })
    assert response.status_code == 200
    assert 'event: error' not in response.text
    event = ''
    actual = []
    content = ''
    for line in response.text.splitlines():
        if line.startswith('event: '):
            event = line[7:]
        elif line.startswith('data: '):
            data = json.loads(line[6:])
            if event == 'metadata' and data.get('provider') != 'auto':
                actual.append((data.get('provider'), data.get('model')))
            if event == 'done':
                content = data['full_response']
    assert actual == [('openrouter', get_settings().openrouter_vision_model)]
    assert 'red' in content.lower() and any(word in content for word in ('红', '紅')), content
    [record] = db_session.query(UsageRecord).filter_by(project_id=project_with_brief.id).all()
    assert record.provider == 'openrouter' and record.model == get_settings().openrouter_vision_model


@pytest.mark.skipif('openrouter' not in _AVAILABLE_PROVIDERS, reason='An OpenRouter key is required')
def test_short_analytical_followup_uses_openrouter_deepseek_by_default(client, auth_headers, user_with_keys, project_with_brief, db_session):
    from app.services.model_routing import MODEL_TIERS
    user, _ = user_with_keys
    pid = project_with_brief.id
    db_session.add(ChatMessage(project_id=pid, user_id=user.id, role='assistant', workflow_step='naming', thread_id=0,
        content='The two candidates are Quay House / 碼頭小舍 and Shen House / 申舍. Target audiences speak English and Mandarin.'))
    db_session.commit()
    response = client.post(f'/projects/{pid}/chat/stream', headers=auth_headers, json={
        'message': 'Which names have pronunciation risks?', 'workflow_step': 'naming', 'agent': 'naming_director',
    })
    assert response.status_code == 200
    assert 'event: error' not in response.text
    event = ''
    actual = []
    content = ''
    for line in response.text.splitlines():
        if line.startswith('event: '):
            event = line[7:]
        elif line.startswith('data: '):
            data = json.loads(line[6:])
            if event == 'metadata' and data.get('provider') != 'auto':
                actual.append((data.get('provider'), data.get('model')))
            if event == 'done':
                content = data['full_response']
    assert actual[0] == ('openrouter', MODEL_TIERS['openrouter']['strong'])
    assert 'All providers failed' not in content
    assert 'quay' in content.lower() and 'shen' in content.lower(), content
    records = db_session.query(UsageRecord).filter_by(project_id=pid, workflow_step='naming').all()
    assert records and records[0].provider == 'openrouter' and records[0].model == MODEL_TIERS['openrouter']['strong']
