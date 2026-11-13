"""Customer-panel copy-back preserves drafts, project isolation and retry semantics."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import threading

from app.models import InDesignCopyBack, OrgMember, Organization, OutputDocument, Project, User, WorkflowStep


def setup_project(client, headers):
    project = client.post('/projects', headers=headers, json={'name': 'Panel pilot', 'project_type': 'hotel'}).json()
    original = client.post(f"/projects/{project['id']}/outputs", headers=headers, json={
        'title': 'Naming / 命名', 'output_type': 'naming', 'content_markdown': 'Original English / 中文',
    }).json()
    return project['id'], original['id']


def payload(output_id):
    return {'request_id': 'indesign-test-request-0001', 'title': 'Customer edits / 修改',
            'content_markdown': 'Updated copy / 修改后的文案', 'source_document': 'Customer.indd',
            'source_output_ids': [output_id]}


def test_copy_back_creates_a_separate_draft_and_keeps_approval_and_workflow(client, auth_headers, db_session):
    pid, output_id = setup_project(client, auth_headers)
    original = db_session.get(OutputDocument, output_id)
    original.status = 'approved'
    review = db_session.query(WorkflowStep).filter_by(project_id=pid, step_key='client_review').first()
    before = review.status
    db_session.commit()
    response = client.post(f'/projects/{pid}/indesign/copy-back', headers=auth_headers, json=payload(output_id))
    assert response.status_code == 201, response.text
    data = response.json()
    assert data['id'] != output_id and data['status'] == 'draft' and data['output_type'] == 'client_review'
    assert data['content_markdown'] == payload(output_id)['content_markdown']
    assert json.loads(data['content_json'])['source_output_ids'] == [output_id]
    original = db_session.get(OutputDocument, output_id)
    review = db_session.query(WorkflowStep).filter_by(project_id=pid, step_key='client_review').first()
    assert original.content_markdown == 'Original English / 中文' and original.status == 'approved'
    assert review.status == before


def test_retry_after_lost_response_returns_the_same_draft_and_rejects_changed_payload(client, auth_headers, db_session):
    pid, output_id = setup_project(client, auth_headers)
    body = payload(output_id)
    first = client.post(f'/projects/{pid}/indesign/copy-back', headers=auth_headers, json=body)
    retry = client.post(f'/projects/{pid}/indesign/copy-back', headers=auth_headers, json=body)
    assert first.status_code == 201 and retry.status_code == 200
    assert first.json()['id'] == retry.json()['id']
    assert db_session.query(InDesignCopyBack).count() == 1
    assert db_session.query(OutputDocument).filter_by(project_id=pid).count() == 2
    body['content_markdown'] = 'Different edits'
    assert client.post(f'/projects/{pid}/indesign/copy-back', headers=auth_headers, json=body).status_code == 409


def test_copy_back_rejects_foreign_sources_and_unauthorized_projects(client, auth_headers, auth_token, db_session):
    pid, output_id = setup_project(client, auth_headers)
    other = User(email='other-panel@test.dev', name='Other', password_hash='unused')
    db_session.add(other); db_session.flush()
    hidden = Project(name='Private', project_type='hotel', owner_id=other.id)
    db_session.add(hidden); db_session.flush()
    foreign = OutputDocument(project_id=hidden.id, title='Private copy', output_type='naming', content_markdown='Private')
    db_session.add(foreign); db_session.commit()
    foreign_id, hidden_id = foreign.id, hidden.id
    assert client.post(f'/projects/{pid}/indesign/copy-back', headers=auth_headers, json=payload(foreign_id)).status_code == 422
    assert client.post(f'/projects/{hidden_id}/indesign/copy-back', headers=auth_headers, json=payload(output_id)).status_code == 404
    assert client.post(f'/projects/{pid}/indesign/copy-back', json=payload(output_id)).status_code == 401
    assert db_session.query(InDesignCopyBack).count() == 0


def test_viewer_can_read_outputs_but_cannot_copy_back_even_after_a_prior_success(client, auth_headers, auth_token, db_session):
    pid, output_id = setup_project(client, auth_headers)
    org = Organization(name='Pilot studio', slug='pilot-studio')
    db_session.add(org); db_session.flush()
    project = db_session.get(Project, pid); project.org_id = org.id
    membership = OrgMember(org_id=org.id, user_id=auth_token[1], role='member')
    db_session.add(membership); db_session.commit()
    body = payload(output_id)
    assert client.post(f'/projects/{pid}/indesign/copy-back', headers=auth_headers, json=body).status_code == 201
    membership = db_session.query(OrgMember).filter_by(user_id=auth_token[1]).one()
    membership.role = 'viewer'; db_session.commit()
    assert client.get(f'/projects/{pid}/outputs', headers=auth_headers).status_code == 200
    assert client.post(f'/projects/{pid}/indesign/copy-back', headers=auth_headers, json=body).status_code == 403


def test_copy_back_validates_size_and_whitespace(client, auth_headers):
    pid, output_id = setup_project(client, auth_headers)
    for field, value in [('content_markdown', ' '), ('content_markdown', 'x' * 200001), ('title', ' '), ('request_id', 'short')]:
        body = {**payload(output_id), field: value}
        assert client.post(f'/projects/{pid}/indesign/copy-back', headers=auth_headers, json=body).status_code == 422


def test_real_panel_client_signs_in_reads_and_retries_copy_back_over_http(client, auth_headers, db_session):
    pid, output_id = setup_project(client, auth_headers)
    class Bridge(BaseHTTPRequestHandler):
        def dispatch(self):
            raw = self.rfile.read(int(self.headers.get('Content-Length', '0')))
            # Deliberately do not forward cookies: the panel must use its bearer.
            client.cookies.clear()
            result = client.request(self.command, self.path.removeprefix('/api'), content=raw or None,
                                    headers={'Authorization': self.headers.get('Authorization', ''), 'Content-Type': 'application/json'})
            self.send_response(result.status_code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(result.content)))
            self.end_headers(); self.wfile.write(result.content)
        do_GET = dispatch
        do_POST = dispatch
        def log_message(self, *args):
            pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Bridge)
    worker = threading.Thread(target=server.serve_forever, daemon=True); worker.start()
    module = Path(__file__).resolve().parents[3] / 'packages/indesign-plugin/client.js'
    script = r'''
const assert = require('node:assert/strict');
const {StudioClient} = require(process.argv[1]);
(async () => {
    const origin = process.argv[2], projectId = Number(process.argv[3]), outputId = Number(process.argv[4]);
    const client = new StudioClient({fetch, allowedOrigins:[origin]});
    await client.connect(origin);
    await client.login('test@brandstack.dev', 'testpassword123');
    assert.ok((await client.projects()).some(project => project.id === projectId));
    assert.ok((await client.outputs(projectId)).some(output => output.id === outputId));
    assert.ok((await client.deck(projectId)).slides.length);
    const preview = {request_id:'indesign-http-roundtrip-00001', title:'Designer review', content_markdown:'English / 中文', source_document:'Pilot.indd', source_output_ids:[outputId]};
    const first = await client.copyBack(projectId, preview), retry = await client.copyBack(projectId, preview);
    assert.equal(first.id, retry.id); assert.equal(first.status,'draft');
    console.log('PASS: bearer login, projects, outputs, deck and idempotent bilingual copy-back');
})().catch(error => { console.error(error.message); process.exitCode = 1; });
'''
    try:
        result = subprocess.run(['node', '-e', script, str(module), f'http://127.0.0.1:{server.server_port}', str(pid), str(output_id)],
                                capture_output=True, text=True, timeout=20)
        assert result.returncode == 0, result.stdout + result.stderr
        assert 'PASS:' in result.stdout
    finally:
        server.shutdown(); server.server_close(); worker.join(timeout=2)
    assert db_session.query(InDesignCopyBack).count() == 1
