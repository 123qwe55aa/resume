import copy,json
from pathlib import Path
from xml.etree import ElementTree
import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient
from app import db
from app.main import create_app
from app.content import split_points,phone_href
from app.config import Settings
from app.auth import hash_password

@pytest.fixture
def client(tmp_path):
    cfg=Settings(database=tmp_path/'site.sqlite3', password_hash=hash_password('temporary-test-only-password'), secure_cookie=False, allowed_hosts=['testserver'])
    with TestClient(create_app(cfg)) as c:
        c.app_settings=cfg
        yield c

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
    # Rich text that is no longer shown publicly is still intact for the admin.
    draft=client.get('/api/admin/content').json()['draft']
    assert '<strong>SOC monitoring:</strong>' in draft['translations']['en']['work.shenzhenenergy.body']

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

    # Bearer token can manage blog posts and upload images without CSRF/cookies
    assert client.get('/api/admin/blog/posts',headers=bearer).status_code==200
    up=client.post('/api/admin/blog/upload',content=b'\xff\xd8\xff\xe0testjpg',headers=dict(bearer,**{'Content-Type':'image/jpeg'}))
    assert up.status_code==201 and up.json()['url'].startswith('/blog-media/')
    img_url=up.json()['url']
    assert client.get(img_url).content==b'\xff\xd8\xff\xe0testjpg'
    upd=client.put(f'/api/admin/blog/posts/{post_id}',json={
        'type':'vlog','date':'2026-12-31','published':True,'tags':'日常, Vlog',
        'zh':{'title':'第一支 Vlog（已发布）','summary':'周末随拍','body':'第一段\n\n第二段'},
        'videoUrl':'https://cdn.tobyleons.xyz/vlog1.mp4',
        'images':[img_url]
    },headers=bearer)
    assert upd.status_code==200 and upd.json()['item']['published'] is True and upd.json()['item']['images']==[img_url]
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

def public_payload(client):
    return json.loads(BeautifulSoup(client.get('/').text,'html.parser').select_one('#i18n-data').string)

def test_retired_entries_are_not_public_but_stay_editable(client):
    html=client.get('/').text
    for retired in ('美团','Meituan','深圳能源','Shenzhen Energy','E-Gongda','lol-status','League of Legends'):assert retired not in html
    login(client)
    assert client.get('/api/admin/content').json()['draft']['translations']['en']['work.meituan.role']=='Delivery Rider'

def test_payload_covers_every_translated_node_and_keeps_project_text(client):
    soup=BeautifulSoup(client.get('/').text,'html.parser');payload=public_payload(client)
    for lang in ('zh','en'):
        for node in soup.select('[data-i18n]'):assert payload[lang]['text'][node['data-i18n']]
        for node in soup.select('[data-i18n-label]'):assert payload[lang]['text'][node['data-i18n-label']]
    for lang,values in db.published(client.app_settings.database)['translations'].items():
        for key,points in payload[lang]['points'].items():
            assert ''.join(''.join(points).split())==''.join(values[key].split())

def test_split_points_keeps_numbers_and_technical_names():
    assert split_points('drift under 1 mm; halved (62 s -> 31 s)。A；B')==['drift under 1 mm;','halved (62 s -> 31 s)。','A；','B']
    text='Cut build time from 62 s -> 31 s with Node.js 22. All 6/6 tests pass, e.g. Docker. 耗时 62 s -> 31 s。通过 6/6 测试。'
    assert split_points(text)==['Cut build time from 62 s -> 31 s with Node.js 22.','All 6/6 tests pass, e.g. Docker. 耗时 62 s -> 31 s。','通过 6/6 测试。']

def test_homepage_structure_and_scripts(client):
    soup=BeautifulSoup(client.get('/').text,'html.parser')
    assert soup.select_one('#loading') is not None
    assert len(soup.select('h1'))==1
    assert [a['href'] for a in soup.select('.nav-extras a')]==['/stl/','/blog/','/icon-hop/','/scrap-heart/']
    assert soup.select_one('a[href="tel:+8613356567960"] strong').text=='13356567960'
    # The only scripts are the external file and inert JSON data.
    assert all(s.get('src') or s.get('type')=='application/json' for s in soup.select('script'))

def test_phone_href():
    def href(text):return phone_href({'translations':{'zh':{'contact.fixed.7':text}}})
    assert href('133 5656 7960')=='tel:+8613356567960'
    assert href('+44 20-7946 0000')=='tel:+442079460000'
    assert href('请邮件联系') is None

def test_head_requests(client):
    for path in ('/','/index.html','/index-trade.html','/healthz','/admin','/robots.txt','/sitemap.xml','/stl/','/blog/','/icon-hop/','/scrap-heart/','/api/blog/posts'):
        assert client.head(path).status_code==200,path
    assert client.head('/blog',follow_redirects=False).status_code==308

def test_cache_headers(client):
    soup=BeautifulSoup(client.get('/').text,'html.parser')
    assets=[soup.select_one('link[rel=stylesheet]')['href'],soup.select_one('script[src]')['src']]
    for url in assets:
        r=client.get(url);assert r.status_code==200
        assert r.headers['cache-control']=='public, max-age=31536000, immutable'
        assert client.get(url.split('?')[0]).headers['cache-control']=='no-cache'
        assert client.get(url.split('?')[0]+'?v=stale').headers['cache-control']=='no-cache'
    for path in ('/','/blog/','/stl/','/icon-hop/'):assert client.get(path).headers['cache-control']=='no-cache'
    for path in ('/admin','/healthz','/api/blog/posts','/api/admin/content'):assert client.get(path).headers['cache-control']=='no-store'

def test_security_headers(client):
    for path in ('/','/admin','/stl/','/blog/','/icon-hop/','/scrap-heart/','/static/site.css'):
        h=client.get(path).headers
        assert (h['x-content-type-options'],h['referrer-policy'],h['x-frame-options'])==('nosniff','same-origin','SAMEORIGIN'),path
    csp=dict(d.strip().split(' ',1) for d in client.get('/').headers['content-security-policy'].split(';'))
    assert csp['script-src']=="'self'"
    assert 'https://cdn.tobyleons.xyz' in csp['img-src']
    assert "'unsafe-inline'" in client.get('/index-trade.html').headers['content-security-policy'].split('style-src')[0]
    # The games rely on inline scripts, WASM and web fonts, so they carry no CSP.
    assert 'content-security-policy' not in client.get('/icon-hop/').headers

def test_seo_and_not_found_pages(client):
    soup=BeautifulSoup(client.get('/').text,'html.parser')
    assert soup.select_one('meta[name=description]')['content']
    assert soup.select_one('link[rel=canonical]')['href']=='https://tobyleons.xyz/'
    for name in ('title','description','url','image'):assert soup.select_one(f'meta[property="og:{name}"]')['content']
    assert 'Sitemap: https://tobyleons.xyz/sitemap.xml' in client.get('/robots.txt').text
    sitemap=ElementTree.fromstring(client.get('/sitemap.xml').text)
    for loc in sitemap.iter('{http://www.sitemaps.org/schemas/sitemap/0.9}loc'):assert client.get(loc.text.replace('https://tobyleons.xyz','')).status_code==200
    browser={'Accept':'text/html,application/xhtml+xml'}
    for path in ('/missing','/blog/missing'):
        r=client.get(path,headers=browser)
        assert r.status_code==404 and BeautifulSoup(r.text,'html.parser').select_one('a[href="/"]')
    assert client.get('/missing').json()=={'detail':'Not Found'}
    assert client.get('/api/missing',headers=browser).json()=={'detail':'Not Found'}

def test_microcopy_upgrade_only_touches_default_text(tmp_path):
    path=tmp_path/'site.sqlite3';db.initialize(path)
    # Recreate a database from before the upgrade: one default, one reworded entry, one private edit.
    with db.connect(path) as c:
        old=json.loads(c.execute('SELECT content FROM versions').fetchone()[0])
        en=old['translations']['en']
        en.update({'credentials.eyebrow':'Priority signal','fit.eyebrow':'My own wording','footer.title':'Online now — reach out'})
        c.execute('UPDATE versions SET content=?',(json.dumps(old),))
        en['hero.title']='Unpublished edit'
        c.execute('UPDATE state SET draft=?',(json.dumps(old),))
        c.execute('DELETE FROM content_upgrades')
    db.initialize(path)
    live=db.published(path)['translations']['en'];state=db.read_state(path)
    assert (live['credentials.eyebrow'],live['fit.eyebrow'],live['footer.title'])==('background','My own wording','Get in touch')
    assert live['hero.title']!='Unpublished edit' and state['draft']['translations']['en']['hero.title']=='Unpublished edit'
    assert state['draft']['translations']['en']['footer.title']=='Get in touch'
    # Restoring the old version is respected on the next start.
    db.change(path,'restore',state['revision'],version_id=1);db.initialize(path)
    assert db.published(path)['translations']['en']['footer.title']=='Online now — reach out'
