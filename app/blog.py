import hashlib,json,re,secrets
from datetime import datetime,timezone,timedelta
from urllib.parse import urlsplit
from app.db import connect

CN_TZ=timezone(timedelta(hours=8))
DATE_RE=re.compile(r'^\d{4}-\d{2}-\d{2}$')
SLUG_RE=re.compile(r'^[a-z0-9][a-z0-9-]{0,79}$')

class InvalidBlogPost(ValueError):pass

def _clean_url(value,field):
    if value is None:return ''
    if not isinstance(value,str):raise InvalidBlogPost(f'Invalid {field}')
    s=value.strip()
    if not s:return ''
    if len(s)>2048 or any(c.isspace() for c in s):raise InvalidBlogPost(f'Invalid {field}')
    p=urlsplit(s)
    if p.scheme not in ('http','https') or not p.netloc:raise InvalidBlogPost(f'{field} must be an http(s) URL')
    return s

def _clean_media_url(value,field):
    if value is None:return ''
    if not isinstance(value,str):raise InvalidBlogPost(f'Invalid {field}')
    s=value.strip()
    if not s:return ''
    if len(s)>2048 or any(c.isspace() for c in s):raise InvalidBlogPost(f'Invalid {field}')
    if s.startswith('/blog-media/') and '..' not in s:return s
    p=urlsplit(s)
    if p.scheme not in ('http','https') or not p.netloc:raise InvalidBlogPost(f'{field} must be /blog-media/... or an http(s) URL')
    return s

def _clean_images(value):
    if value is None:return []
    if isinstance(value,str):raw=[line.strip() for line in value.replace('\r\n','\n').split('\n')]
    elif isinstance(value,list):
        if any(not isinstance(x,str) for x in value):raise InvalidBlogPost('Invalid images')
        raw=[x.strip() for x in value]
    else:raise InvalidBlogPost('Invalid images')
    out=[]
    for item in raw:
        if not item:continue
        cleaned=_clean_media_url(item,'images')
        if cleaned not in out:out.append(cleaned)
    if len(out)>12:raise InvalidBlogPost('At most 12 images are allowed')
    return out

def _clean_text(value,field,limit=50000):
    if value is None:return ''
    if isinstance(value,list):
        parts=[]
        for item in value:
            if not isinstance(item,str):raise InvalidBlogPost(f'Invalid {field}')
            t=item.strip()
            if t:parts.append(t)
        s='\n\n'.join(parts)
    elif isinstance(value,str):
        s=value.replace('\r\n','\n').strip()
    else:
        raise InvalidBlogPost(f'Invalid {field}')
    if len(s)>limit:raise InvalidBlogPost(f'{field} is too long')
    return s

def _split_paragraphs(text):
    if not text:return []
    return [p.strip() for p in re.split(r'\n\s*\n',text.strip()) if p.strip()]

def _clean_tags(value):
    if value is None:return []
    if isinstance(value,str):raw=[x.strip() for x in value.replace('，',',').split(',')]
    elif isinstance(value,list):
        if any(not isinstance(x,str) for x in value):raise InvalidBlogPost('Invalid tags')
        raw=[x.strip() for x in value]
    else:raise InvalidBlogPost('Invalid tags')
    out=[]
    for t in raw:
        if not t:continue
        if len(t)>40:raise InvalidBlogPost('Tag too long')
        if t not in out:out.append(t)
    if len(out)>12:raise InvalidBlogPost('At most 12 tags are allowed')
    return out

def _make_slug(raw_slug,title_en,title_zh):
    if raw_slug:
        s=re.sub(r'[^a-z0-9-]+','-',str(raw_slug).strip().lower()).strip('-')
        if SLUG_RE.match(s):return s
    base=re.sub(r'[^a-z0-9]+','-',(title_en or '').lower()).strip('-')
    if base and len(base)>=3:return base[:60]
    stamp=datetime.now(CN_TZ).strftime('%Y%m%d-%H%M%S')
    return f'post-{stamp}-{secrets.token_hex(2)}'

def validate_post(data):
    if not isinstance(data,dict):raise InvalidBlogPost('Post payload must be an object')
    kind=str(data.get('type') or data.get('kind') or 'blog').strip().lower()
    if kind not in ('blog','vlog'):raise InvalidBlogPost('type must be blog or vlog')
    date=str(data.get('date') or datetime.now(CN_TZ).strftime('%Y-%m-%d')).strip()
    if not DATE_RE.match(date):raise InvalidBlogPost('date must be YYYY-MM-DD')
    published=bool(data.get('published',True))
    tags=_clean_tags(data.get('tags'))

    zh=data.get('zh') if isinstance(data.get('zh'),dict) else {}
    en=data.get('en') if isinstance(data.get('en'),dict) else {}
    title_zh=_clean_text(zh.get('title',data.get('title_zh','')),'zh.title',300)
    summary_zh=_clean_text(zh.get('summary',data.get('summary_zh','')),'zh.summary',2000)
    body_zh=_clean_text(zh.get('body',data.get('body_zh','')),'zh.body',50000)
    title_en=_clean_text(en.get('title',data.get('title_en','')),'en.title',300)
    summary_en=_clean_text(en.get('summary',data.get('summary_en','')),'en.summary',2000)
    body_en=_clean_text(en.get('body',data.get('body_en','')),'en.body',50000)
    if not title_zh and not title_en:raise InvalidBlogPost('At least one of zh.title or en.title is required')

    url=_clean_url(data.get('url'),'url')
    video_url=_clean_url(data.get('videoUrl',data.get('video_url')),'videoUrl')
    embed_url=_clean_url(data.get('embedUrl',data.get('embed_url')),'embedUrl')
    poster=_clean_media_url(data.get('poster'),'poster')
    images=_clean_images(data.get('images'))
    slug=_make_slug(data.get('slug'),title_en,title_zh)

    return dict(
        slug=slug,kind=kind,published=1 if published else 0,date=date,tags=tags,
        title_zh=title_zh,summary_zh=summary_zh,body_zh=body_zh,
        title_en=title_en,summary_en=summary_en,body_en=body_en,
        url=url,video_url=video_url,embed_url=embed_url,poster=poster,images=images,
    )

def _row_to_item(row):
    return {
        'id':row['id'],
        'slug':row['slug'],
        'type':row['kind'],
        'published':bool(row['published']),
        'date':row['date'],
        'tags':json.loads(row['tags']),
        'url':row['url'],
        'videoUrl':row['video_url'],
        'embedUrl':row['embed_url'],
        'poster':row['poster'],
        'images':json.loads(row['images']) if 'images' in row.keys() and row['images'] else [],
        'zh':{
            'title':row['title_zh'],
            'summary':row['summary_zh'],
            'body':_split_paragraphs(row['body_zh']),
            'bodyText':row['body_zh'],
        },
        'en':{
            'title':row['title_en'],
            'summary':row['summary_en'],
            'body':_split_paragraphs(row['body_en']),
            'bodyText':row['body_en'],
        },
        'createdAt':row['created_at'],
        'updatedAt':row['updated_at'],
    }

def list_posts(path,include_drafts=False):
    sql='SELECT * FROM blog_posts'
    if not include_drafts:sql+=' WHERE published=1'
    sql+=' ORDER BY date DESC, id DESC'
    with connect(path) as c:
        return [_row_to_item(r) for r in c.execute(sql)]

def get_post(path,post_id):
    with connect(path) as c:
        r=c.execute('SELECT * FROM blog_posts WHERE id=?',(post_id,)).fetchone()
    return _row_to_item(r) if r else None

def create_post(path,data):
    v=validate_post(data)
    with connect(path) as c:
        slug=v['slug']
        if c.execute('SELECT 1 FROM blog_posts WHERE slug=?',(slug,)).fetchone():
            slug=f"{slug[:68]}-{secrets.token_hex(2)}"
        cur=c.execute(
            '''INSERT INTO blog_posts(slug,kind,published,date,tags,title_zh,summary_zh,body_zh,title_en,summary_en,body_en,url,video_url,embed_url,poster,images)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (slug,v['kind'],v['published'],v['date'],json.dumps(v['tags'],ensure_ascii=False),
             v['title_zh'],v['summary_zh'],v['body_zh'],v['title_en'],v['summary_en'],v['body_en'],
             v['url'],v['video_url'],v['embed_url'],v['poster'],json.dumps(v['images'],ensure_ascii=False))
        )
        row=c.execute('SELECT * FROM blog_posts WHERE id=?',(cur.lastrowid,)).fetchone()
    return _row_to_item(row)

def update_post(path,post_id,data):
    v=validate_post(data)
    with connect(path) as c:
        existing=c.execute('SELECT slug FROM blog_posts WHERE id=?',(post_id,)).fetchone()
        if not existing:raise KeyError('Post not found')
        slug=v['slug'] if data.get('slug') else existing['slug']
        if slug!=existing['slug'] and c.execute('SELECT 1 FROM blog_posts WHERE slug=? AND id!=?',(slug,post_id)).fetchone():
            raise InvalidBlogPost('Slug already exists')
        c.execute(
            '''UPDATE blog_posts SET slug=?,kind=?,published=?,date=?,tags=?,
               title_zh=?,summary_zh=?,body_zh=?,title_en=?,summary_en=?,body_en=?,
               url=?,video_url=?,embed_url=?,poster=?,images=?,updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now')
               WHERE id=?''',
            (slug,v['kind'],v['published'],v['date'],json.dumps(v['tags'],ensure_ascii=False),
             v['title_zh'],v['summary_zh'],v['body_zh'],v['title_en'],v['summary_en'],v['body_en'],
             v['url'],v['video_url'],v['embed_url'],v['poster'],json.dumps(v['images'],ensure_ascii=False),post_id)
        )
        row=c.execute('SELECT * FROM blog_posts WHERE id=?',(post_id,)).fetchone()
    return _row_to_item(row)

def delete_post(path,post_id):
    with connect(path) as c:
        cur=c.execute('DELETE FROM blog_posts WHERE id=?',(post_id,))
        if cur.rowcount==0:raise KeyError('Post not found')

def _hash_api_token(raw):return hashlib.sha256(raw.encode()).hexdigest()

def create_api_token(path,name):
    label=str(name or '').strip()
    if not label or len(label)>80:raise ValueError('Token name must be 1-80 characters')
    raw='tb_'+secrets.token_urlsafe(32)
    prefix=raw[:11]+'…'
    digest=_hash_api_token(raw)
    with connect(path) as c:
        cur=c.execute('INSERT INTO api_tokens(name,token_prefix,token_hash) VALUES(?,?,?)',(label,prefix,digest))
        row=c.execute('SELECT id,name,token_prefix,created_at,last_used_at,revoked_at FROM api_tokens WHERE id=?',(cur.lastrowid,)).fetchone()
    return raw,dict(row)

def list_api_tokens(path):
    with connect(path) as c:
        return [dict(r) for r in c.execute('SELECT id,name,token_prefix,created_at,last_used_at,revoked_at FROM api_tokens ORDER BY id DESC')]

def revoke_api_token(path,token_id):
    with connect(path) as c:
        cur=c.execute("UPDATE api_tokens SET revoked_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=? AND revoked_at IS NULL",(token_id,))
        if cur.rowcount==0:raise KeyError('Token not found or already revoked')

def verify_api_token(path,raw):
    if not raw or len(raw)>256:return False
    digest=_hash_api_token(raw)
    with connect(path) as c:
        row=c.execute('SELECT id FROM api_tokens WHERE token_hash=? AND revoked_at IS NULL',(digest,)).fetchone()
        if not row:return False
        c.execute("UPDATE api_tokens SET last_used_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=?",(row['id'],))
    return True
