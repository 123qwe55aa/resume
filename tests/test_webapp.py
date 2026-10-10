import copy
from pathlib import Path
import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings
from app.auth import hash_password

@pytest.fixture
def client(tmp_path):
    cfg=Settings(database=tmp_path/'site.sqlite3', password_hash=hash_password('temporary-test-only-password'), secure_cookie=False, allowed_hosts=['testserver'])
    with TestClient(create_app(cfg)) as c: yield c

def login(c):
    r=c.post('/api/admin/login',json={'password':'temporary-test-only-password'})
    assert r.status_code==200
    return {'X-CSRF-Token':r.json()['csrf']}

def test_import_and_public_render_preserve_homepage_and_stl(client):
    r=client.get('/'); assert r.status_code==200
    soup=BeautifulSoup(r.text,'html.parser')
    assert soup.title.string=='梁国才 - 中文简历'
    assert soup.select_one('[data-i18n="work.ioai.role"]').text=='数据采集员 / 硬件运维'
    assert soup.select_one('a[href="/stl/"]')
    assert '?v=1' in soup.select_one('[data-download="en"]')['href']
    assert client.get('/stl/').status_code==200
    assert client.get('/stl/vendor/three.module.js').status_code==200
    assert client.get('/stl/models/base_plate_layer1.stl').content==Path('stl/models/base_plate_layer1.stl').read_bytes()
    assert client.get('/index-trade.html').content==Path('index-trade.html').read_bytes()
    assert client.get('/.env').status_code==404
    assert client.get('/healthz').json()['database']=='ok'

def test_draft_is_private_publish_updates_both_languages_and_restore(client):
    h=login(client);data=client.get('/api/admin/content').json();d=copy.deepcopy(data['draft'])
    d['translations']['zh']['hero.title']='测试中文名'
    d['translations']['en']['hero.title']='Test English Name'
    d['downloads']['en']['version']=2
    r=client.put('/api/admin/draft',json={'content':d,'revision':data['revision']},headers=h);assert r.status_code==200
    assert '测试中文名' not in client.get('/').text
    assert '测试中文名' in client.get('/admin/preview').text
    rev=r.json()['revision'];assert client.post('/api/admin/publish',json={'revision':rev},headers=h).status_code==200
    soup=BeautifulSoup(client.get('/').text,'html.parser')
    assert soup.select_one('[data-i18n="hero.title"]').text=='测试中文名'
    assert 'Test English Name' in client.get('/').text
    assert soup.select_one('[data-download="en"]')['href'].endswith('?v=2')
    state=client.get('/api/admin/content').json()
    assert client.post('/api/admin/restore',json={'version_id':1,'revision':state['revision']},headers=h).status_code==200
    assert '测试中文名' not in client.get('/').text

def test_auth_csrf_logout_and_login_limits(client):
    assert client.get('/api/admin/content').status_code==401
    assert client.get('/admin/preview',follow_redirects=False).status_code==303
    assert client.post('/api/admin/login',json={'password':'wrong'}).status_code==401
    h=login(client)
    assert client.post('/api/admin/publish',json={'revision':1}).status_code==403
    assert client.post('/api/admin/publish',json={'revision':1},headers=dict(h,Origin='https://evil.example')).status_code==403
    assert client.post('/api/admin/logout',headers=h).status_code==200
    assert client.get('/api/admin/content').status_code==401
    for _ in range(10):client.post('/api/admin/login',json={'password':'wrong'})
    assert client.post('/api/admin/login',json={'password':'wrong'}).status_code==429

def test_validation_and_concurrent_edits(client):
    h=login(client);s=client.get('/api/admin/content').json();d=s['draft']
    invalid=copy.deepcopy(d);del invalid['translations']['en']['hero.title']
    assert client.put('/api/admin/draft',json={'content':invalid,'revision':s['revision']},headers=h).status_code==422
    invalid=copy.deepcopy(d);invalid['translations']['en']['work.shenzhenenergy.body']='<img src=x onerror=alert(1)>'
    assert client.put('/api/admin/draft',json={'content':invalid,'revision':s['revision']},headers=h).status_code==422
    invalid=copy.deepcopy(d);invalid['downloads']['en']['url']='javascript:alert(1)'
    assert client.put('/api/admin/draft',json={'content':invalid,'revision':s['revision']},headers=h).status_code==422
    assert client.put('/api/admin/draft',json={'content':d,'revision':s['revision']},headers=h).status_code==200
    assert client.put('/api/admin/draft',json={'content':d,'revision':s['revision']},headers=h).status_code==409
    assert client.post('/api/admin/publish',json={'revision':s['revision']},headers=h).status_code==409

def test_text_is_escaped_but_existing_rich_text_is_preserved(client):
    h=login(client);s=client.get('/api/admin/content').json();s['draft']['translations']['zh']['hero.title']='<script>alert(1)</script>'
    r=client.put('/api/admin/draft',json={'content':s['draft'],'revision':s['revision']},headers=h)
    assert r.status_code==200
    client.post('/api/admin/publish',json={'revision':r.json()['revision']},headers=h)
    soup=BeautifulSoup(client.get('/').text,'html.parser')
    assert soup.select_one('[data-i18n="hero.title"]').find('script') is None
    assert soup.select_one('[data-i18n="hero.title"]').text=='<script>alert(1)</script>'
    import json,re
    translations=json.loads(re.search(r'const translations = (.*?);</script>',client.get('/').text,re.S)[1])
    assert '<strong>SOC monitoring:</strong>' in translations['en']['work.shenzhenenergy.body']
