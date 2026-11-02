from datetime import datetime, timedelta
import pytest
from app.models import User, ChatMessage
from app.core.security import create_access_token, hash_password

@pytest.fixture
def agency(client,auth_headers,db_session):
    org=client.post('/organizations',json={'name':'Agency permissions'},headers=auth_headers).json()
    viewer=User(email='viewer@agency-test.dev',name='Studio reader',password_hash=hash_password('password123'))
    db_session.add(viewer);db_session.commit();db_session.refresh(viewer)
    viewer_id,viewer_email=viewer.id,viewer.email
    client.post(f"/organizations/{org['id']}/members",json={'email':viewer_email,'role':'viewer'},headers=auth_headers).raise_for_status()
    headers={'Authorization':f'Bearer {create_access_token(str(viewer_id))}'}
    project=client.post('/projects',json={'name':'Shared studio project','org_id':org['id']},headers=auth_headers).json();pid=project['id']
    output=client.post(f'/projects/{pid}/outputs',json={'title':'A direction','content_markdown':'Original studio direction.'},headers=auth_headers).json()
    thread=client.post(f'/projects/{pid}/chat/threads',json={'workflow_step':'intake','title':'Studio conversation'},headers=auth_headers).json()
    source=client.post(f'/projects/{pid}/source-materials',json={'title':'Studio reference','content':'Reference notes.'},headers=auth_headers).json()
    feedback=client.post(f'/projects/{pid}/feedback',json={'feedback_text':'Please follow this up.'},headers=auth_headers).json()
    access=client.post(f'/projects/{pid}/client-access',json={'role':'commenter'},headers=auth_headers).json()
    return dict(org=org['id'],pid=pid,output=output['id'],thread=thread['id'],source=source['id'],feedback=feedback['id'],access=access['id'],viewer=viewer_id,headers=headers)

@pytest.mark.parametrize('method,path,payload',[
    ('PUT','/projects/{pid}/brief',{'content_markdown':'Viewer edit'}),
    ('POST','/projects/{pid}/brief/generate',{}),
    ('POST','/projects/{pid}/outputs',{'title':'Viewer output','content_markdown':'Viewer content'}),
    ('PUT','/outputs/{output}',{'title':'Viewer edit','content_markdown':'Viewer content'}),
    ('PATCH','/outputs/{output}/status',{'status':'reviewed'}),
    ('POST','/outputs/{output}/submit',{}),
    ('POST','/outputs/{output}/approve',{}),
    ('POST','/outputs/{output}/reject',{}),
    ('POST','/outputs/{output}/critique',{'provider':'mock','model':'mock-brandstack'}),
    ('POST','/projects/{pid}/chat/threads',{'workflow_step':'intake'}),
    ('PATCH','/projects/{pid}/chat/threads/{thread}',{'title':'Viewer edit'}),
    ('DELETE','/projects/{pid}/chat/threads/{thread}',None),
    ('POST','/projects/{pid}/chat/stream',{'message':'Viewer message','provider':'mock','model':'mock-brandstack'}),
    ('POST','/projects/{pid}/chat/brainstorm/stream',{'message':'Viewer message','provider':'mock','model':'mock-brandstack'}),
    ('POST','/projects/{pid}/chat/multimodal/stream',{'message':'Viewer message','provider':'mock','model':'mock-brandstack','attachments':[]}),
    ('GET','/projects/{pid}/chat/stream/resume?thread_id=anything',None),
    ('POST','/projects/{pid}/client-access',{'role':'commenter'}),
    ('GET','/projects/{pid}/client-access',None),
    ('DELETE','/projects/{pid}/client-access/{access}',None),
    ('PATCH','/projects/{pid}/workflow/intake',{'status':'completed'}),
    ('PUT','/projects/{pid}/workflow/reorder',{'step_keys':['intake']}),
    ('DELETE','/source-materials/{source}',None),
    ('PATCH','/feedback/{feedback}',{'status':'addressed'}),
    ('POST','/projects/{pid}/decisions',{'decision':'Viewer decision'}),
    ('POST','/projects/{pid}/presentation/start',None),
])
def test_viewers_cannot_change_or_publish_project_work(client,agency,method,path,payload):
    response=client.request(method,path.format(**agency),json=payload,headers=agency['headers'])
    assert response.status_code==403,(method,path,response.text)
    assert 'view-only' in response.json()['detail']


def test_viewers_can_read_project_materials_and_export_without_editing(client,agency,auth_headers):
    paths=[f"/projects/{agency['pid']}",f"/projects/{agency['pid']}/outputs",f"/projects/{agency['pid']}/brief",f"/projects/{agency['pid']}/chat/threads",f"/projects/{agency['pid']}/chat/messages",f"/projects/{agency['pid']}/feedback",f"/projects/{agency['pid']}/source-materials",f"/outputs/{agency['output']}/versions",f"/outputs/{agency['output']}/approvals"]
    for path in paths:assert client.get(path,headers=agency['headers']).status_code==200,path
    assert client.get(f"/projects/{agency['pid']}",headers=agency['headers']).json()['can_edit'] is False
    assert next(row for row in client.get('/projects',headers=agency['headers']).json() if row['id']==agency['pid'])['can_edit'] is False
    assert client.get(f"/projects/{agency['pid']}",headers=auth_headers).json()['can_edit'] is True
    assert client.post(f"/projects/{agency['pid']}/exports/markdown",headers=agency['headers']).status_code==200
    assert client.get(f"/projects/{agency['pid']}/outputs",headers=auth_headers).json()[0]['content_markdown']=='Original studio direction.'


def test_viewer_uploads_are_denied_and_members_retain_edit_access(client,agency,auth_headers):
    response=client.post(f"/projects/{agency['pid']}/source-materials/upload",files={'file':('viewer.txt',b'Not allowed','text/plain')},headers=agency['headers'])
    assert response.status_code==403
    client.patch(f"/organizations/{agency['org']}/members/{agency['viewer']}",json={'role':'member'},headers=auth_headers).raise_for_status()
    assert client.get(f"/projects/{agency['pid']}",headers=agency['headers']).json()['can_edit'] is True
    assert client.put(f"/outputs/{agency['output']}",json={'content_markdown':'An authorized member edit.'},headers=agency['headers']).status_code==200


def test_chat_pages_start_with_the_latest_messages_and_prepend_earlier_history_in_order(client,auth_headers,auth_token,db_session):
    project=client.post('/projects',json={'name':'Conversation ordering'},headers=auth_headers).json();start=datetime(2026,1,1)
    for index in range(65):db_session.add(ChatMessage(project_id=project['id'],user_id=auth_token[1],role='user',content=f'Message {index}',created_at=start+timedelta(seconds=index),thread_id=0))
    db_session.commit()
    newest=client.get(f"/projects/{project['id']}/chat/messages?limit=50",headers=auth_headers).json()
    earlier=client.get(f"/projects/{project['id']}/chat/messages?limit=50&offset=50",headers=auth_headers).json()
    assert newest[0]['content']=='Message 15' and newest[-1]['content']=='Message 64'
    assert [row['content'] for row in earlier+newest]==[f'Message {index}' for index in range(65)]


def test_custom_workflow_removals_persist_across_reads_and_reordering(client,auth_headers):
    project=client.post('/projects',json={'name':'Custom studio process'},headers=auth_headers).json();pid=project['id']
    before=client.get(f'/projects/{pid}/workflow',headers=auth_headers).json();removed=before[-1]['step_key']
    response=client.delete(f'/projects/{pid}/workflow/{removed}',headers=auth_headers)
    assert response.status_code==200
    assert all(step['step_key']!=removed for step in response.json())
    retained=client.get(f'/projects/{pid}/workflow',headers=auth_headers).json()
    assert len(retained)==len(before)-1
    assert all(step['step_key']!=removed for step in retained)
    invalid=[step['step_key'] for step in retained];invalid[-1]=invalid[0]
    assert client.put(f'/projects/{pid}/workflow/reorder',json={'step_keys':invalid},headers=auth_headers).status_code==400


def test_a_presenter_downgraded_to_viewer_cannot_modify_the_live_room(client,agency,auth_headers):
    from starlette.websockets import WebSocketDisconnect
    client.patch(f"/organizations/{agency['org']}/members/{agency['viewer']}",json={'role':'member'},headers=auth_headers).raise_for_status()
    room=client.post(f"/projects/{agency['pid']}/presentation/start",headers=agency['headers']).json()['room_id']
    client.cookies.set('brandstack_token',agency['headers']['Authorization'].split(' ',1)[1])
    with client.websocket_connect(f'/presentation/{room}/presenter') as presenter:
        assert presenter.receive_json()['type']=='presenter_status'
        client.cookies.clear()
        client.patch(f"/organizations/{agency['org']}/members/{agency['viewer']}",json={'role':'viewer'},headers=auth_headers).raise_for_status()
        presenter.send_json({'type':'slide_change','slide_index':1})
        with pytest.raises(WebSocketDisconnect):presenter.receive_json()


def test_admins_cannot_assign_owner_access_or_remove_an_owner(client,agency,auth_headers,auth_token,db_session):
    client.patch(f"/organizations/{agency['org']}/members/{agency['viewer']}",json={'role':'admin'},headers=auth_headers).raise_for_status()
    candidate=User(email='candidate@agency-test.dev',name='New teammate',password_hash=hash_password('password123'))
    db_session.add(candidate);db_session.commit();db_session.refresh(candidate);email=candidate.email
    endpoint=f"/organizations/{agency['org']}/members"
    assert client.post(endpoint,json={'email':email,'role':'owner'},headers=agency['headers']).status_code==403
    assert client.delete(f"{endpoint}/{auth_token[1]}",headers=agency['headers']).status_code==403
    assert client.post(endpoint,json={'email':email,'role':'member'},headers=agency['headers']).status_code==200


def test_a_project_creator_loses_studio_access_after_downgrade_and_removal(client,agency,auth_headers):
    endpoint=f"/organizations/{agency['org']}/members/{agency['viewer']}"
    client.patch(endpoint,json={'role':'member'},headers=auth_headers).raise_for_status()
    created=client.post('/projects',json={'name':'Orchard departure audit','org_id':agency['org']},headers=agency['headers']).json();pid=created['id']
    output=client.post(f'/projects/{pid}/outputs',json={'title':'Orchard confidential direction','content_markdown':'Orchard confidential thinking.'},headers=agency['headers']).json()
    client.patch(endpoint,json={'role':'viewer'},headers=auth_headers).raise_for_status()
    assert client.get(f'/projects/{pid}',headers=agency['headers']).json()['can_edit'] is False
    assert client.put(f"/outputs/{output['id']}",json={'content_markdown':'Not authorized'},headers=agency['headers']).status_code==403
    client.delete(endpoint,headers=auth_headers).raise_for_status()
    for suffix in ['', '/brief','/outputs','/context','/next-step','/analytics']:
        assert client.get(f'/projects/{pid}{suffix}',headers=agency['headers']).status_code==404,suffix
    assert all(row['id']!=pid for row in client.get('/projects',headers=agency['headers']).json())
    assert all(row['id']!=pid for row in client.get('/projects/dashboard/stats',headers=agency['headers']).json()['projects'])
    search=client.get('/projects/search-context?q=Orchard',headers=agency['headers'])
    assert search.status_code==200
    assert all(row['project_id']!=pid for row in search.json()['results'])
