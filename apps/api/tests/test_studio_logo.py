import io
from pathlib import Path
import pytest
from PIL import Image
from app.core.config import get_settings

SVG=b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 30"><path fill="#365b47" d="M0 0h100v30H0z"/></svg>'

@pytest.fixture
def organization(client,auth_headers,monkeypatch,tmp_path):
    monkeypatch.setattr(get_settings(),'upload_dir',str(tmp_path))
    response=client.post('/organizations',json={'name':'Fieldwork Studio'},headers=auth_headers)
    response.raise_for_status()
    return response.json()

@pytest.mark.parametrize('format,mime,extension',[('SVG','image/svg+xml','.svg'),('PNG','image/png','.png'),('JPEG','image/jpeg','.jpg')])
def test_studio_logos_are_readable_and_use_the_configured_upload_directory(client,auth_headers,organization,tmp_path,format,mime,extension):
    data=SVG
    if format!='SVG':
        buffer=io.BytesIO();Image.new('RGB',(12,8),'#365b47').save(buffer,format=format);data=buffer.getvalue()
    response=client.post(f"/organizations/{organization['id']}/logo",files={'logo':('studio.wrong-extension',data,mime)},headers=auth_headers)
    assert response.status_code==200
    url=response.json()['logo_url']
    assert url.startswith('/uploads/org-logos/') and url.endswith(extension)
    assert (tmp_path/url.removeprefix('/uploads/')).read_bytes()==data
    assert client.get(f"/organizations/{organization['id']}",headers=auth_headers).json()['logo_url']==url

@pytest.mark.parametrize('content,mime,status',[
    (b'not an image','image/png',400),
    (b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>','image/svg+xml',400),
    (b'<svg xmlns="http://www.w3.org/2000/svg"><image href="https://example.com/logo.png"/></svg>','image/svg+xml',400),
    (b'x'*(2*1024*1024+1),'image/png',413),
    (b'%PDF-example','application/pdf',415),
])
def test_invalid_logos_keep_the_existing_studio_identity(client,auth_headers,organization,content,mime,status):
    endpoint=f"/organizations/{organization['id']}/logo"
    saved=client.post(endpoint,files={'logo':('logo.svg',SVG,'image/svg+xml')},headers=auth_headers).json()['logo_url']
    response=client.post(endpoint,files={'logo':('bad-file',content,mime)},headers=auth_headers)
    assert response.status_code==status
    assert client.get(f"/organizations/{organization['id']}",headers=auth_headers).json()['logo_url']==saved


def test_removing_a_logo_keeps_other_branding_settings(client,auth_headers,organization):
    endpoint=f"/organizations/{organization['id']}/logo"
    client.post(endpoint,files={'logo':('logo.svg',SVG,'image/svg+xml')},headers=auth_headers).raise_for_status()
    response=client.delete(endpoint,headers=auth_headers)
    assert response.status_code==200
    assert response.json()['logo_url']==''
    assert response.json()['primary_color']==organization['primary_color']
    assert response.json()['name']==organization['name']
