from datetime import datetime, timedelta, timezone
import pytest
from starlette.websockets import WebSocketDisconnect
from app.models import ClientAccess


def shared_project(client, headers, expires_days=None):
    project=client.post('/projects',json={'name':'Morrow House'},headers=headers).json()
    output=client.post(f"/projects/{project['id']}/outputs",json={'title':'Local knowledge','output_type':'positioning','content_markdown':'A considered welcome.'},headers=headers).json()
    client.patch(f"/outputs/{output['id']}/status",json={'status':'reviewed'},headers=headers).raise_for_status()
    access=client.post(f"/projects/{project['id']}/client-access",json={'role':'commenter','expires_days':expires_days},headers=headers).json()
    return project,output,access


def test_expiring_links_accept_sqlite_dates_and_reject_expired_access(client,auth_headers,db_session):
    project,output,access=shared_project(client,auth_headers,30)
    assert client.get(f"/client/{access['token']}").status_code==200
    row=db_session.query(ClientAccess).filter_by(id=access['id']).one()
    row.expires_at=datetime.now(timezone.utc)-timedelta(days=1);db_session.commit()
    for suffix in ['', '/feedback', '/presentation']:
        assert client.get(f"/client/{access['token']}{suffix}").status_code==403
    assert client.post(f"/client/{access['token']}/outputs/{output['id']}/approve",json={'signer_name':'Jordan','signature_text':'Jordan','agreed':True}).status_code==403


def test_presentation_tracks_shared_work_without_waiting_for_ai(client,auth_headers,monkeypatch):
    async def no_model_calls(*args,**kwargs): raise AssertionError('Public presentation reads must not call a model')
    from app.services.model_router import ModelRouter
    monkeypatch.setattr(ModelRouter,'complete',no_model_calls)
    project,output,access=shared_project(client,auth_headers)
    url=f"/client/{access['token']}/presentation"
    response=client.get(url);assert response.status_code==200
    assert response.json()[0]['content']=='A considered welcome.'
    client.put(f"/outputs/{output['id']}",json={'title':'A fresh direction','content_markdown':'Updated shared thinking.','content_json':{}},headers=auth_headers).raise_for_status()
    assert client.get(url).json()==[]
    client.post(f"/outputs/{output['id']}/submit",json={},headers=auth_headers).raise_for_status()
    slides=client.get(url).json()
    assert slides[0]['title']=='A fresh direction'
    assert slides[0]['content']=='Updated shared thinking.'
    assert 'Updated shared thinking' in slides[0]['narration']
    client.patch(f"/outputs/{output['id']}/status",json={'status':'draft'},headers=auth_headers).raise_for_status()
    assert client.get(url).json()==[]


@pytest.mark.parametrize('action,status',[('approve','approved'),('reject','rejected')])
def test_signed_decisions_appear_in_client_history(client,auth_headers,action,status):
    project,output,access=shared_project(client,auth_headers)
    response=client.post(f"/client/{access['token']}/outputs/{output['id']}/{action}",json={'signer_name':'Jordan Lee','signature_text':'Jordan Lee','comment':'A useful direction.','agreed':True})
    assert response.status_code==200
    assert response.json()['status']==status
    feedback=client.get(f"/client/{access['token']}/feedback").json()
    assert feedback[0]['action']==action
    assert feedback[0]['stakeholder']=='Jordan Lee'
    assert feedback[0]['feedback_text']=='A useful direction.'


def test_drafts_cannot_be_signed_through_old_links(client,auth_headers):
    project,output,access=shared_project(client,auth_headers)
    client.patch(f"/outputs/{output['id']}/status",json={'status':'draft'},headers=auth_headers).raise_for_status()
    response=client.post(f"/client/{access['token']}/outputs/{output['id']}/approve",json={'signer_name':'Jordan','signature_text':'Jordan','agreed':True})
    assert response.status_code==404


def test_expired_tokens_cannot_join_live_rooms(client,auth_headers,db_session):
    project,output,access=shared_project(client,auth_headers)
    room=client.post(f"/projects/{project['id']}/presentation/start",headers=auth_headers).json()['room_id']
    row=db_session.query(ClientAccess).filter_by(id=access['id']).one()
    row.expires_at=datetime.now(timezone.utc)-timedelta(days=1);db_session.commit()
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/presentation/{room}/client/{access['token']}"): pass


def test_ending_a_presentation_notifies_clients(client,auth_headers):
    project,output,access=shared_project(client,auth_headers)
    room=client.post(f"/projects/{project['id']}/presentation/start",headers=auth_headers).json()['room_id']
    with client.websocket_connect(f"/presentation/{room}/client/{access['token']}") as ws:
        assert ws.receive_json()['type']=='presenter_status'
        assert client.post(f'/presentation/{room}/end',headers=auth_headers).status_code==200
        assert ws.receive_json()['type']=='room_ended'


def test_revoking_a_link_disconnects_an_existing_live_client(client,auth_headers):
    project,output,access=shared_project(client,auth_headers)
    room=client.post(f"/projects/{project['id']}/presentation/start",headers=auth_headers).json()['room_id']
    with client.websocket_connect(f"/presentation/{room}/client/{access['token']}") as ws:
        assert ws.receive_json()['type']=='presenter_status'
        assert client.delete(f"/projects/{project['id']}/client-access/{access['id']}",headers=auth_headers).status_code==200
        assert ws.receive_json()['type']=='access_revoked'
    assert client.get(f"/client/{access['token']}").status_code==404


@pytest.mark.parametrize('payload',[{'role':'owner'},{'expires_days':-1},{'expires_days':0}])
def test_invalid_client_permissions_and_expiry_are_rejected(client,auth_headers,payload):
    project=client.post('/projects',json={'name':'Access validation'},headers=auth_headers).json()
    assert client.post(f"/projects/{project['id']}/client-access",json=payload,headers=auth_headers).status_code==422


def test_client_questions_use_shared_work_without_private_brief_or_drafts(client,auth_headers,monkeypatch):
    project,output,access=shared_project(client,auth_headers)
    client.put(f"/projects/{project['id']}/brief",json={'content_markdown':'PRIVATE: acquisition budget is confidential','content_json':{}},headers=auth_headers).raise_for_status()
    client.post(f"/projects/{project['id']}/outputs",json={'title':'Private draft','content_markdown':'UNSHARED INTERNAL NOTES'},headers=auth_headers).raise_for_status()
    captured=[]
    async def answer(self,provider,model,messages,**kwargs):
        captured.extend(messages)
        return 'A local welcome.'
    from app.services.model_router import ModelRouter
    monkeypatch.setattr(ModelRouter,'complete',answer)
    room=client.post(f"/projects/{project['id']}/presentation/start",headers=auth_headers).json()['room_id']
    with client.websocket_connect(f"/presentation/{room}/client/{access['token']}") as ws:
        ws.receive_json();ws.send_json({'type':'question','question':'What is the direction?'})
        assert ws.receive_json()['type']=='qa_answer'
    content=' '.join(message['content'] for message in captured)
    assert 'A considered welcome.' in content
    assert 'PRIVATE' not in content
    assert 'UNSHARED' not in content


def test_studio_feedback_inbox_includes_action_date_and_preserves_message_when_addressed(client,auth_headers):
    project,output,access=shared_project(client,auth_headers)
    comment=client.post(f"/client/{access['token']}/feedback",json={'feedback_text':'Please make the local partnerships more specific.','output_document_id':output['id'],'stakeholder':'Jordan'}).json()
    inbox=client.get(f"/projects/{project['id']}/feedback",headers=auth_headers).json()
    item=next(row for row in inbox if row['id']==comment['id'])
    assert item['action']=='comment'
    assert item['created_at']
    assert item['status']=='open'
    response=client.patch(f"/feedback/{item['id']}",json={'status':'addressed'},headers=auth_headers)
    assert response.status_code==200
    assert response.json()['status']=='addressed'
    assert response.json()['feedback_text']==item['feedback_text']
    history=client.get(f"/client/{access['token']}/feedback").json()
    assert history[0]['feedback_text']==item['feedback_text']
    assert client.patch(f"/feedback/{item['id']}",json={'status':'open'},headers=auth_headers).json()['status']=='open'


def test_studio_approval_history_identifies_the_client_signer(client,auth_headers):
    project,output,access=shared_project(client,auth_headers)
    client.post(f"/client/{access['token']}/outputs/{output['id']}/approve",json={'signer_name':'Jordan Lee','signature_text':'Jordan Lee','agreed':True}).raise_for_status()
    record=client.get(f"/outputs/{output['id']}/approvals",headers=auth_headers).json()[0]
    assert record['user_name']=='Jordan Lee'
    assert record['signer_name']=='Jordan Lee'
    assert record['client_access_id']==access['id']
    item=client.get(f"/projects/{project['id']}/feedback",headers=auth_headers).json()[0]
    assert item['action']=='approve'


def test_public_feedback_cannot_forge_unsigned_decisions_or_comment_on_a_withdrawn_draft(client,auth_headers):
    project,output,access=shared_project(client,auth_headers)
    endpoint=f"/client/{access['token']}/feedback"
    assert client.post(endpoint,json={'feedback_text':'Approved','output_document_id':output['id'],'action':'approve'}).status_code==400
    assert client.post(endpoint,json={'feedback_text':'   ','output_document_id':output['id']}).status_code==400
    client.patch(f"/outputs/{output['id']}/status",json={'status':'draft'},headers=auth_headers).raise_for_status()
    assert client.post(endpoint,json={'feedback_text':'An obsolete comment','output_document_id':output['id']}).status_code==404
    assert client.get(f"/projects/{project['id']}/feedback",headers=auth_headers).json()==[]


def test_feedback_updates_broadcast_to_other_studio_sessions(client,auth_headers,monkeypatch):
    project,output,access=shared_project(client,auth_headers)
    events=[]
    async def record_event(project_id,event): events.append((project_id,event))
    monkeypatch.setattr('app.routers.project_data.publish',record_event)
    response=client.post(f"/projects/{project['id']}/feedback",json={'feedback_text':'Studio follow-up'},headers=auth_headers)
    assert response.status_code==200
    item=response.json()
    assert events[-1][1]['type']=='client_feedback'
    client.patch(f"/feedback/{item['id']}",json={'status':'addressed'},headers=auth_headers).raise_for_status()
    assert events[-1]==(project['id'],{'type':'feedback_updated','feedback_id':item['id'],'status':'addressed'})


@pytest.mark.parametrize('status',['reviewed','approved','used_in_deck','rejected'])
def test_revisions_need_fresh_studio_review_before_clients_see_them(client,auth_headers,status):
    project,output,access=shared_project(client,auth_headers)
    client.patch(f"/outputs/{output['id']}/status",json={'status':status},headers=auth_headers).raise_for_status()
    response=client.put(f"/outputs/{output['id']}",json={'title':'A revised direction','content_markdown':'A new territory still in development.'},headers=auth_headers)
    assert response.status_code==200
    assert response.json()['status']=='draft'
    assert client.get(f"/client/{access['token']}").json()['outputs']==[]
    assert client.get(f"/client/{access['token']}/presentation").json()==[]
    client.post(f"/outputs/{output['id']}/submit",json={},headers=auth_headers).raise_for_status()
    shared=client.get(f"/client/{access['token']}").json()['outputs']
    assert shared[0]['content_markdown']=='A new territory still in development.'
    assert shared[0]['status']=='reviewed'


def test_unchanged_saves_preserve_the_existing_approval(client,auth_headers):
    project,output,access=shared_project(client,auth_headers)
    client.post(f"/client/{access['token']}/outputs/{output['id']}/approve",json={'signer_name':'Jordan','signature_text':'Jordan','agreed':True}).raise_for_status()
    response=client.put(f"/outputs/{output['id']}",json={'title':output['title'],'content_markdown':output['content_markdown']},headers=auth_headers)
    assert response.json()['status']=='approved'
    assert client.get(f"/client/{access['token']}").json()['outputs'][0]['status']=='approved'


def test_generated_workflow_summaries_stay_private_until_submitted(client,auth_headers,monkeypatch):
    project,output,access=shared_project(client,auth_headers)
    from app.services.model_router import ModelRouter
    monkeypatch.setattr(ModelRouter,'_get_all_keys',lambda self:{'mock':'fixture'})
    async def summary(*args,**kwargs): return 'INTERNAL: supplier budget and strategy discussion.'
    monkeypatch.setattr(ModelRouter,'complete',summary)
    client.patch(f"/projects/{project['id']}/workflow/positioning",json={'status':'completed'},headers=auth_headers).raise_for_status()
    outputs=client.get(f"/projects/{project['id']}/outputs",headers=auth_headers).json()
    generated=next(row for row in outputs if row['output_type']=='positioning_summary')
    assert generated['status']=='draft'
    assert generated['agent_id']=='system_summary'
    public=client.get(f"/client/{access['token']}").json()['outputs']
    assert all(row['id']!=generated['id'] for row in public)


def test_a_live_revision_does_not_keep_an_old_client_approval(client,auth_headers):
    project,output,access=shared_project(client,auth_headers)
    client.post(f"/client/{access['token']}/outputs/{output['id']}/approve",json={'signer_name':'Jordan','signature_text':'Jordan','agreed':True}).raise_for_status()
    room=client.post(f"/projects/{project['id']}/presentation/start",headers=auth_headers).json()['room_id']
    client.cookies.set('brandstack_token',auth_headers['Authorization'].split(' ',1)[1])
    with client.websocket_connect(f'/presentation/{room}/presenter') as presenter:
        assert presenter.receive_json()['type']=='presenter_status'
        presenter.send_json({'type':'revision_approved','output_id':output['id'],'content':'A revised direction shared live.'})
        assert presenter.receive_json()['type']=='revision_applied'
    shared=client.get(f"/client/{access['token']}").json()['outputs'][0]
    assert shared['content_markdown']=='A revised direction shared live.'
    assert shared['status']=='reviewed'


def test_legacy_summary_privacy_correction_preserves_content_and_deliberate_studio_reviews(client,auth_headers,db_session):
    from app.models import OutputDocument
    from app.services.summary_privacy import protect_legacy_summaries
    project=client.post('/projects',json={'name':'Legacy review'},headers=auth_headers).json()
    records=[]
    for name in ['Automatic internal summary','Deliberately shared summary','Approved summary']:
        records.append(client.post(f"/projects/{project['id']}/outputs",json={'title':name,'content_markdown':name+' original content','agent_id':'system_summary'},headers=auth_headers).json())
    legacy=db_session.query(OutputDocument).filter_by(id=records[0]['id']).one()
    legacy.status='reviewed';db_session.commit()
    client.patch(f"/outputs/{records[1]['id']}/status",json={'status':'reviewed'},headers=auth_headers).raise_for_status()
    client.patch(f"/outputs/{records[2]['id']}/status",json={'status':'approved'},headers=auth_headers).raise_for_status()
    assert protect_legacy_summaries(db_session.connection())==1
    db_session.commit();db_session.expire_all()
    assert protect_legacy_summaries(db_session.connection())==0
    db_session.commit()
    rows=client.get(f"/projects/{project['id']}/outputs",headers=auth_headers).json()
    by_id={row['id']:row for row in rows}
    assert by_id[records[0]['id']]['status']=='draft'
    assert by_id[records[0]['id']]['content_markdown']==records[0]['content_markdown']
    assert by_id[records[1]['id']]['status']=='reviewed'
    assert by_id[records[2]['id']]['status']=='approved'
