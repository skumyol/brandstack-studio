#!/usr/bin/env python3
"""Run inside an isolated API image; no paid provider or real account is used.

Mount this file read-only and execute it with the image's virtualenv Python.
The container needs test APP_SECRET/JWT_SECRET/ENCRYPTION_KEY values. Its data
directory must be disposable: the check registers an account and saves work.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import urllib.error
import urllib.request


def check_resources():
    from app.core.config import get_settings
    from app.services.deck import build_deck_json, validate_deck
    from app.services.prompts import WORKFLOW_STEPS, _MASTER_PROMPT_PATH, build_chat_prompt, load_step_playbook

    settings = get_settings()
    assert settings.app_env == 'production'
    assert os.getuid() != 0, 'The API must run as an unprivileged user'
    missing = [key for key, _ in WORKFLOW_STEPS if not load_step_playbook(key)]
    assert not missing, f'Missing packaged playbooks: {missing}'
    assert _MASTER_PROMPT_PATH.is_file(), 'Missing master prompt'
    prompt = build_chat_prompt('Container check', 'hotel', '', 'brand_strategist', 'naming', 'Two bilingual names')[0]['content']
    assert 'Language and bilingual work' in prompt and 'Quality bar:' in prompt
    project = SimpleNamespace(name='Container check / 港畔', project_type='hotel', style_profile_id=None)
    assert not validate_deck(build_deck_json(project, [])), 'Deck schema unavailable or invalid'
    skills = Path(settings.hermes_skills_dir) / 'brandstack'
    assert all((skills / f'{key}.md').is_file() for key, _ in WORKFLOW_STEPS)
    assert settings.model_routing_policy == 'openrouter_first'
    assert not Path('.env').exists(), 'Local secrets must not be copied into the image'
    for directory in [Path(settings.upload_dir), Path(settings.checkpointer_db_path).parent]:
        with tempfile.TemporaryFile(dir=directory):
            pass
    print('PASS: production mode, unprivileged user, master prompt, every playbook, deck schema, skills and writable data paths', flush=True)


def main():
    # The script is mounted outside the app directory; include runtime sources.
    sys.path.insert(0, str(Path.cwd()))
    check_resources()
    base = 'http://127.0.0.1:8765'
    log = tempfile.TemporaryFile(mode='w+')
    server = None

    def request(method, path, body=None, token=None):
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['Authorization'] = f'Bearer {token}'
        data = json.dumps(body).encode() if body is not None else None
        with urllib.request.urlopen(urllib.request.Request(base + path, data=data, headers=headers, method=method), timeout=30) as response:
            return response.read(), response.headers

    def data(method, path, body=None, token=None):
        raw, headers = request(method, path, body, token)
        return json.loads(raw), headers

    def start():
        process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8765'], stdout=log, stderr=log)
        deadline = time.monotonic() + 30
        while process.poll() is None and time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(base + '/health', timeout=0.5) as response:
                    if response.status == 200:
                        return process
            except (OSError, urllib.error.URLError):
                time.sleep(0.1)
        process.terminate()
        process.wait(timeout=10)
        raise AssertionError('Container API failed to become healthy')

    def stop(process):
        if process and process.poll() is None:
            process.terminate()
            process.wait(timeout=10)

    try:
        server = start()
        account, headers = data('POST', '/auth/register', {'email': f'container-{time.time_ns()}@brandstack.dev', 'name': 'Container verification', 'password': 'Container-smoke-password-923!'})
        cookie = headers.get('Set-Cookie', '').lower()
        assert 'httponly' in cookie and 'secure' in cookie and 'samesite=lax' in cookie
        token = account['access_token']
        project, _ = data('POST', '/projects', {'name': 'Container verification / 港畔'}, token)
        pid = project['id']
        output, _ = data('POST', f'/projects/{pid}/outputs', {'title': '命名 / Naming', 'output_type': 'naming', 'content_markdown': '# Naming / 命名\n\nHarbour House / 港畔\n\nBILINGUAL CONTAINER SENTINEL'}, token)
        for format in ['markdown', 'deck-json', 'docx', 'pptx', 'idml', 'indesign', 'pdf']:
            raw, _ = request('POST', f'/projects/{pid}/exports/{format}', token=token)
            assert raw, f'Empty {format} export'
            if format == 'deck-json':
                deck = json.loads(raw)
                assert not deck.get('_validation_errors'), deck.get('_validation_errors')
                assert 'BILINGUAL CONTAINER SENTINEL' in ''.join(slide.get('body', '') for slide in deck['slides'])
            if format in ['docx', 'pptx', 'idml']:
                assert raw.startswith(b'PK'), f'Invalid {format} archive'
            if format == 'pdf':
                from pypdf import PdfReader
                from io import BytesIO
                assert raw.startswith(b'%PDF-'), 'Invalid PDF document'
                text = ''.join(page.extract_text() for page in PdfReader(BytesIO(raw)).pages)
                assert 'BILINGUAL CONTAINER SENTINEL' in text and '港畔' in text
        print('PASS: HTTP sign-in, Secure/HttpOnly cookie, project persistence and all seven bilingual export endpoints', flush=True)
        stream, headers = request('POST', f'/projects/{pid}/chat/stream', {'provider': 'mock', 'model': 'mock-brandstack', 'workflow_step': 'client_review', 'message': 'A container transport check.'}, token)
        assert 'text/event-stream' in headers.get('Content-Type', '')
        assert b'event: chunk' in stream and b'event: done' in stream and b'event: error' not in stream
        stop(server)
        server = start()
        saved, _ = data('GET', f'/projects/{pid}/outputs', token=token)
        assert any(item['id'] == output['id'] for item in saved)
        resumed, _ = request('GET', f'/projects/{pid}/chat/stream/resume?thread_id=proj-{pid}-default', token=token)
        assert b'event: done' in resumed and b'event: error' not in resumed
        print('PASS: real HTTP stream and persisted SQLite checkpoint/output recovery after API process restart', flush=True)
    except BaseException:
        stop(server)
        log.seek(0)
        print(log.read()[-6000:], file=sys.stderr)
        raise
    finally:
        stop(server)
        log.close()


if __name__ == '__main__':
    main()
