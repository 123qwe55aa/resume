import json,re,sqlite3
from contextlib import contextmanager
from app.config import ROOT
from app.content import validate_content

class Conflict(Exception):pass

# One-time wording fixes for content already stored in a database. Only untouched
# default text is replaced, so anything reworded in the admin is left alone.
COPY_UPGRADE='2026-12-microcopy'
COPY_CHANGES=[
    ('en','credentials.eyebrow','priority signal','background'),
    ('en','fit.eyebrow','fit','What I am looking for'),
    ('en','footer.title','online now - reach out','Get in touch'),
]

def upgrade_copy(content):
    changed=False
    for lang,key,old,new in COPY_CHANGES:
        values=content['translations'][lang]
        if re.sub(r'\s*[—–-]\s*',' - ',values.get(key,'')).strip().lower()==old:
            values[key]=new;changed=True
    return changed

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
        c.executescript((ROOT/'migrations/002_blog.sql').read_text())
        c.executescript((ROOT/'migrations/003_content_upgrades.sql').read_text())
        cols={r[1] for r in c.execute('PRAGMA table_info(blog_posts)')}
        if 'images' not in cols:
            c.execute("ALTER TABLE blog_posts ADD COLUMN images TEXT NOT NULL DEFAULT '[]'")
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT 1 FROM state').fetchone():
            seed=validate_content(json.loads((ROOT/'app/seed.json').read_text()))
            raw=json.dumps(seed,ensure_ascii=False)
            id=c.execute('INSERT INTO versions(content,reason) VALUES(?,?)',(raw,'Initial import')).lastrowid
            c.execute('INSERT INTO state VALUES(1,?,?,1)',(raw,id))
        if not c.execute('SELECT 1 FROM content_upgrades WHERE id=?',(COPY_UPGRADE,)).fetchone():
            state=c.execute('SELECT draft,published_id FROM state WHERE id=1').fetchone()
            draft=json.loads(state['draft']);published_id=state['published_id']
            live=json.loads(c.execute('SELECT content FROM versions WHERE id=?',(published_id,)).fetchone()[0])
            # Draft and live text are upgraded separately: unpublished edits stay unpublished,
            # and the previous live version remains restorable from the history.
            draft_changed=upgrade_copy(draft);live_changed=upgrade_copy(live)
            if live_changed:
                published_id=c.execute('INSERT INTO versions(content,reason) VALUES(?,?)',(json.dumps(live,ensure_ascii=False),'Copy polish')).lastrowid
            if draft_changed or live_changed:
                c.execute('UPDATE state SET draft=?,published_id=?,revision=revision+1 WHERE id=1',(json.dumps(draft,ensure_ascii=False),published_id))
            c.execute('INSERT INTO content_upgrades(id) VALUES(?)',(COPY_UPGRADE,))
        if not c.execute('SELECT 1 FROM blog_meta WHERE id=1 AND seeded=1').fetchone():
            blog_seed_file=ROOT/'blog/posts.json'
            if blog_seed_file.exists() and not c.execute('SELECT 1 FROM blog_posts LIMIT 1').fetchone():
                items=json.loads(blog_seed_file.read_text()).get('items',[])
                for item in items:
                    zh=item.get('zh') or {}; en=item.get('en') or {}
                    body_zh='\n\n'.join(zh.get('body',[])) if isinstance(zh.get('body'),list) else str(zh.get('body',''))
                    body_en='\n\n'.join(en.get('body',[])) if isinstance(en.get('body'),list) else str(en.get('body',''))
                    c.execute(
                        '''INSERT OR IGNORE INTO blog_posts(slug,kind,published,date,tags,title_zh,summary_zh,body_zh,title_en,summary_en,body_en,url,video_url,embed_url,poster)
                           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                        (item.get('id','welcome'),item.get('type','blog'),1,item.get('date','2026-12-31'),
                         json.dumps(item.get('tags',[]),ensure_ascii=False),
                         zh.get('title',''),zh.get('summary',''),body_zh,
                         en.get('title',''),en.get('summary',''),body_en,
                         item.get('url',''),item.get('videoUrl',''),item.get('embedUrl',''),item.get('poster',''))
                    )
            c.execute('INSERT OR REPLACE INTO blog_meta(id,seeded) VALUES(1,1)')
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
