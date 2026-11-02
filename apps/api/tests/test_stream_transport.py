"""SSE responses must remain unbuffered when an HTTP proxy supports gzip."""
import pytest


@pytest.mark.parametrize("path", ["stream", "brainstorm/stream", "multimodal/stream", "stream/resume"])
def test_ai_streams_prevent_proxy_transformation(client, auth_headers, path):
    project = client.post("/projects", json={"name": "Stream transport"}, headers=auth_headers)
    assert project.status_code == 200
    project_id = project.json()["id"]
    url = f"/projects/{project_id}/chat/{path}"
    if path == "stream/resume":
        response = client.get(url, params={"thread_id": "transport-missing-checkpoint"}, headers=auth_headers)
    else:
        response = client.post(url, json={
            "message": "Describe a distinctive neighbourhood hotel.",
            "provider": "mock", "model": "mock-brandstack",
            "workflow_step": "intake", "agent": "brand_strategist", "attachments": [],
        }, headers=auth_headers)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "no-transform" in response.headers["cache-control"]
    assert response.headers["x-accel-buffering"] == "no"
    assert "event:" in response.text


@pytest.mark.parametrize('path',['stream','brainstorm/stream','multimodal/stream'])
def test_auto_streams_identify_preview_responses_as_mock(client,auth_headers,db_session,monkeypatch,path):
    import json
    from sqlalchemy.orm import sessionmaker
    from app.services import graph_nodes
    monkeypatch.setattr(graph_nodes,'test_session_factory',sessionmaker(bind=db_session.get_bind()))
    project=client.post('/projects',json={'name':'Preview connection'},headers=auth_headers).json()
    response=client.post(f"/projects/{project['id']}/chat/{path}",json={'message':'Explore a neighbourhood direction.','provider':'auto','model':'auto','workflow_step':'intake','attachments':[]},headers=auth_headers)
    assert response.status_code==200
    event='';providers=[]
    for line in response.text.splitlines():
        if line.startswith('event: '): event=line[7:]
        if line.startswith('data: ') and event=='metadata': providers.append(json.loads(line[6:]).get('provider'))
    assert 'mock' in providers
    assert 'event: done' in response.text
