import copy,json,sqlite3
from pathlib import Path
from fastapi.testclient import TestClient
from app import db
from app.config import Settings
from app.auth import hash_password
from app.main import create_app

def test_restart_does_not_overwrite_content_and_backup_restores(tmp_path):
    from scripts.backup import backup,restore
    path=tmp_path/'source.sqlite3';db.initialize(path)
    state=db.read_state(path);edited=copy.deepcopy(state['draft']);edited['translations']['zh']['hero.title']='持久化内容'
    db.change(path,'draft',state['revision'],edited)
    db.change(path,'publish',state['revision']+1)
    db.initialize(path)
    assert db.published(path)['translations']['zh']['hero.title']=='持久化内容'
    with db.connect(path) as c:c.execute('INSERT INTO sessions VALUES(?,?,?)',('test-session','test-csrf',9999999999))
    target=tmp_path/'backup.sqlite3';backup(path,target)
    new=tmp_path/'restored.sqlite3';restore(target,new)
    assert db.published(new)['translations']['zh']['hero.title']=='持久化内容'
    with db.connect(new) as c:assert c.execute('SELECT COUNT(*) FROM sessions').fetchone()[0]==0

def test_admin_page_health_body_limit_and_host_guard(tmp_path):
    cfg=Settings(database=tmp_path/'site.sqlite3',password_hash=hash_password('temporary-test-only-password'),secure_cookie=True,allowed_hosts=['testserver'])
    with TestClient(create_app(cfg)) as c:
        r=c.get('/admin');assert r.status_code==200
        assert 'autocomplete="current-password"' in r.text
        assert c.get('/admin',headers={'Host':'evil.example'}).status_code==400
        assert c.post('/api/admin/login',content='x'*262145).status_code==413
        r=c.post('/api/admin/login',json={'password':'temporary-test-only-password'})
        assert 'Secure' in r.headers['set-cookie'] and 'HttpOnly' in r.headers['set-cookie']

def test_credential_rotation_revokes_sessions(tmp_path):
    cfg=Settings(database=tmp_path/'site.sqlite3',password_hash=hash_password('temporary-test-only-password'),secure_cookie=False,allowed_hosts=['testserver'])
    with TestClient(create_app(cfg)) as c:
        c.post('/api/admin/login',json={'password':'temporary-test-only-password'})
        cookie=c.cookies.get('resume_admin')
        assert c.get('/api/admin/content').status_code==200
    cfg.password_hash=hash_password('another-test-only-password')
    with TestClient(create_app(cfg)) as c:
        c.cookies.set('resume_admin',cookie)
        assert c.get('/api/admin/content').status_code==401
