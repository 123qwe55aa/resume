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
    assert soup.select_one('a[href="/blog/"]').text=='博客'
    assert soup.select_one('a[href="/scrap-heart/"]')
    assert soup.select_one('[data-i18n="nav.blog"]') is None
    assert soup.select_one('a[href="https://cdn.tobyleons.xyz/blog/index.html"]') is None
    assert '?v=1' in soup.select_one('[data-download="en"]')['href']
    assert client.get('/stl/').status_code==200
    assert client.get('/blog/').status_code==200
    assert client.get('/blog/posts.json').status_code==200
    r_blog_noslash=client.get('/blog',follow_redirects=False)
    assert r_blog_noslash.status_code==308 and r_blog_noslash.headers['location']=='/blog/'
    assert client.get('/scrap-heart/').status_code==200
    r_noslash=client.get('/scrap-heart',follow_redirects=False)
    assert r_noslash.status_code==308 and r_noslash.headers['location']=='/scrap-heart/'
    assert client.get('/scrap-heart/manifest.json').status_code==200
    wasm_head=client.head('/scrap-heart/index.wasm')
    assert wasm_head.status_code==200 and wasm_head.headers['content-type'].startswith('application/wasm')
    assert client.head('/scrap-heart/index.pck').status_code==200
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

def test_blog_crud_and_api_token_automation(client):
    # Public seeded post is visible
    pub=client.get('/api/blog/posts')
    assert pub.status_code==200 and len(pub.json()['items'])==1
    # Unauthenticated admin blog & token endpoints rejected
    assert client.get('/api/admin/blog/posts').status_code==401
    assert client.post('/api/admin/blog/posts',json={'zh':{'title':'x'}}).status_code==401
    assert client.get('/api/admin/tokens').status_code==401

    h=login(client)
    # Create a draft post via session
    r=client.post('/api/admin/blog/posts',json={
        'type':'vlog','date':'2026-12-31','published':False,'tags':['日常','Vlog'],
        'zh':{'title':'第一支 Vlog','summary':'周末随拍','body':'第一段\n\n第二段'},
        'videoUrl':'https://cdn.tobyleons.xyz/vlog1.mp4'
    },headers=h)
    assert r.status_code==201
    post_id=r.json()['item']['id']
    # Draft is hidden from public, visible in admin
    assert len(client.get('/api/blog/posts').json()['items'])==1
    assert len(client.get('/api/admin/blog/posts').json()['items'])==2
    # Reject unsafe URL
    assert client.post('/api/admin/blog/posts',json={'zh':{'title':'bad'},'url':'javascript:alert(1)'},headers=h).status_code==422

    # Create an automation API token via session
    t_res=client.post('/api/admin/tokens',json={'name':'CLI Bot'},headers=h)
    assert t_res.status_code==201
    raw_token=t_res.json()['token']
    token_id=t_res.json()['item']['id']
    assert raw_token.startswith('tb_')

    # Logout session so only Bearer token is used
    assert client.post('/api/admin/logout',headers=h).status_code==200
    bearer={'Authorization':f'Bearer {raw_token}'}

    # Bearer token can manage blog posts without CSRF/cookies
    assert client.get('/api/admin/blog/posts',headers=bearer).status_code==200
    upd=client.put(f'/api/admin/blog/posts/{post_id}',json={
        'type':'vlog','date':'2026-12-31','published':True,'tags':'日常, Vlog',
        'zh':{'title':'第一支 Vlog（已发布）','summary':'周末随拍','body':'第一段\n\n第二段'},
        'videoUrl':'https://cdn.tobyleons.xyz/vlog1.mp4'
    },headers=bearer)
    assert upd.status_code==200 and upd.json()['item']['published'] is True
    assert len(client.get('/api/blog/posts').json()['items'])==2

    # Bearer token CANNOT manage tokens (session only)
    assert client.get('/api/admin/tokens',headers=bearer).status_code==401
    assert client.post('/api/admin/tokens',json={'name':'evil'},headers=bearer).status_code==401

    # Delete post via Bearer token
    assert client.delete(f'/api/admin/blog/posts/{post_id}',headers=bearer).status_code==200
    assert len(client.get('/api/blog/posts').json()['items'])==1

    # Revoke token via session and verify Bearer token stops working
    h2=login(client)
    assert client.delete(f'/api/admin/tokens/{token_id}',headers=h2).status_code==200
    assert client.post('/api/admin/logout',headers=h2).status_code==200
    assert client.get('/api/admin/blog/posts',headers=bearer).status_code==401
    assert client.get('/api/admin/blog/posts',headers={'Authorization':'Bearer invalid'}).status_code==401
