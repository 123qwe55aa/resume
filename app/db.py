import json,sqlite3
from contextlib import contextmanager
from app.config import ROOT
from app.content import validate_content

class Conflict(Exception):pass

@contextmanager
def connect(path):
    c=sqlite3.connect(path,timeout=10);c.row_factory=sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    try:
        with c:yield c
    finally:c.close()

def initialize(path):
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    with connect(path) as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.executescript((ROOT/'migrations/001_initial.sql').read_text())
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT 1 FROM state').fetchone():
            path.chmod(0o600)
            return
        seed=validate_content(json.loads((ROOT/'app/seed.json').read_text()))
        raw=json.dumps(seed,ensure_ascii=False)
        id=c.execute('INSERT INTO versions(content,reason) VALUES(?,?)',(raw,'Initial import')).lastrowid
        c.execute('INSERT INTO state VALUES(1,?,?,1)',(raw,id))
    path.chmod(0o600)

def read_state(path):
    with connect(path) as c:
        row=c.execute('SELECT * FROM state WHERE id=1').fetchone()
        history=[dict(r) for r in c.execute('SELECT id,created_at,reason FROM versions ORDER BY id DESC')]
    return dict(draft=json.loads(row['draft']),revision=row['revision'],published_id=row['published_id'],history=history)

def published(path):
    with connect(path) as c:
        return json.loads(c.execute('SELECT v.content FROM versions v JOIN state s ON v.id=s.published_id').fetchone()[0])

def change(path,operation,revision,content=None,version_id=None):
    if type(revision) is not int:raise Conflict('Invalid revision')
    with connect(path) as c:
        c.execute('BEGIN IMMEDIATE')
        s=c.execute('SELECT * FROM state WHERE id=1').fetchone()
        if s['revision']!=revision:raise Conflict('Content changed in another tab; reload before saving.')
        if operation=='draft':
            raw=json.dumps(validate_content(content),ensure_ascii=False)
            c.execute('UPDATE state SET draft=?,revision=revision+1 WHERE id=1',(raw,))
        else:
            raw=s['draft'];reason='Publish'
            if operation=='restore':
                if type(version_id) is not int:raise ValueError('Invalid version')
                old=c.execute('SELECT content FROM versions WHERE id=?',(version_id,)).fetchone()
                if not old:raise ValueError('Version not found')
                raw=old[0];reason=f'Restore version {version_id}'
            validate_content(json.loads(raw))
            id=c.execute('INSERT INTO versions(content,reason) VALUES(?,?)',(raw,reason)).lastrowid
            c.execute('UPDATE state SET draft=?,published_id=?,revision=revision+1 WHERE id=1',(raw,id))
    return read_state(path)
