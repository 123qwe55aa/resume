import hashlib,hmac,json,mimetypes,secrets
from datetime import datetime,timezone,timedelta
mimetypes.add_type('application/wasm','.wasm')
mimetypes.add_type('image/webp','.webp')
from contextlib import asynccontextmanager
from urllib.parse import urlsplit
from fastapi import FastAPI,Request,HTTPException
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import HTMLResponse,RedirectResponse,JSONResponse,FileResponse,PlainTextResponse,Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware
from app.config import Settings,ROOT,SITE_URL
from app.middleware import BodyLimitMiddleware
from app import db,auth,blog
from app.content import SCHEMA,UI,download_urls,alt_download_urls,hero_downloads,phone_href,public_translations,InvalidContent

COOKIE='resume_admin'
SUBAPPS=('/stl','/icon-hop','/scrap-heart','/blog','/blog-media')
SITEMAP_PATHS=('/','/blog/','/stl/','/icon-hop/','/scrap-heart/')
_asset_versions={}

def asset_version(name):
    """Content hash of a file in app/static, recomputed only when the file changes."""
    path=ROOT/'app/static'/name
    try:stamp=path.stat().st_mtime_ns
    except (OSError,ValueError):return None
    if _asset_versions.get(name,(None,))[0]!=stamp:
        _asset_versions[name]=(stamp,hashlib.sha256(path.read_bytes()).hexdigest()[:12])
    return _asset_versions[name][1]

def asset(name):return f'/static/{name}?v={asset_version(name)}'

def in_subapp(path):return any(path==p or path.startswith(p+'/') for p in SUBAPPS)

def content_security_policy(path):
    # The standalone trade page still carries its own inline script.
    scripts="'self' 'unsafe-inline'" if path=='/index-trade.html' else "'self'"
    return ("default-src 'self'; script-src "+scripts+"; style-src 'self' 'unsafe-inline'; media-src 'self' https://cdn.tobyleons.xyz; "
            "img-src 'self' data: https://cdn.tobyleons.xyz; connect-src 'self'; object-src 'none'; frame-ancestors 'self'; base-uri 'self'; form-action 'self'")

def cache_control(request,response):
    path=request.url.path
    if path=='/healthz' or path=='/admin' or path.startswith(('/admin/','/api/')):return 'no-store'
    if path.startswith('/static/'):
        # Immutable only for the exact hash being served, so a stale or invented
        # version can never pin the wrong file in a cache for a year.
        version=request.query_params.get('v')
        if version and response.status_code<400 and version==asset_version(path[len('/static/'):]):
            return 'public, max-age=31536000, immutable'
        return 'no-cache'
    if not in_subapp(path) or response.headers.get('content-type','').startswith('text/html'):return 'no-cache'
    return None

def create_app(settings=None):
    cfg=settings or Settings();cfg.validate()
    @asynccontextmanager
    async def lifespan(app):
        db.initialize(cfg.database)
        auth.sync_credentials(cfg.database,cfg.password_hash)
        yield
    app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=cfg.allowed_hosts)
    app.add_middleware(BodyLimitMiddleware)
    templates=Jinja2Templates(directory=str(ROOT/'app/templates'))
    templates.env.globals['asset']=asset
    def public(path,**options):return app.api_route(path,methods=['GET','HEAD'],**options)
    media_dir=cfg.database.parent/'blog-media'
    media_dir.mkdir(parents=True,exist_ok=True)
    app.mount('/static',StaticFiles(directory=ROOT/'app/static'),name='static')
    app.mount('/stl',StaticFiles(directory=ROOT/'stl',html=True),name='stl')
    app.mount('/blog',StaticFiles(directory=ROOT/'blog',html=True),name='blog')
    app.mount('/blog-media',StaticFiles(directory=media_dir),name='blog-media')
    app.mount('/icon-hop',StaticFiles(directory=ROOT/'icon-hop',html=True),name='icon-hop')
    app.mount('/scrap-heart',StaticFiles(directory=ROOT/'scrap-heart',html=True),name='scrap-heart')

    @app.middleware('http')
    async def safeguards(request,call_next):
        response=await call_next(request)
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Referrer-Policy']='same-origin'
        response.headers['X-Frame-Options']='SAMEORIGIN'
        caching=cache_control(request,response)
        if caching:response.headers['Cache-Control']=caching
        # The mounted games and viewer need inline scripts, WASM and web fonts.
        if not in_subapp(request.url.path):
            response.headers['Content-Security-Policy']=content_security_policy(request.url.path)
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request,exc):
        wants_html='text/html' in request.headers.get('accept','')
        if exc.status_code==404 and wants_html and request.method in ('GET','HEAD') and not request.url.path.startswith('/api/'):
            return templates.TemplateResponse(request=request,name='404.html',context={},status_code=404)
        return await http_exception_handler(request,exc)

    def current(request):return auth.session(cfg.database,request.cookies.get(COOKIE))
    def protect(request,write=False):
        csrf=current(request)
        if not csrf:raise HTTPException(401,'Sign in required')
        if write:
            origin=request.headers.get('origin')
            if request.headers.get('sec-fetch-site')=='cross-site' or origin and urlsplit(origin).netloc!=request.headers.get('host'):
                raise HTTPException(403,'Origin rejected')
            if not hmac.compare_digest(request.headers.get('x-csrf-token',''),csrf):raise HTTPException(403,'CSRF token required')
        return csrf
    def protect_blog(request,write=False):
        auth_header=request.headers.get('authorization','')
        if auth_header.lower().startswith('bearer '):
            raw=auth_header[7:].strip()
            if not blog.verify_api_token(cfg.database,raw):raise HTTPException(401,'Invalid API token')
            return 'token'
        return protect(request,write=write)
    async def payload(request):
        if not request.headers.get('content-type','').startswith('application/json'):raise HTTPException(415,'JSON required')
        try:value=await request.json()
        except ValueError:raise HTTPException(422,'Invalid JSON')
        if not isinstance(value,dict):raise HTTPException(422,'JSON object required')
        return value
    def render(request,content,preview=False):
        return templates.TemplateResponse(request=request,name='index.html',context={'content':content,'i18n':public_translations(content),'ui':UI['zh'],'site_url':SITE_URL,'hero_downloads':hero_downloads(content),'phone_href':phone_href(content),'download_urls':download_urls(content),'alt_download_urls':alt_download_urls(content),'preview':preview})

    @public('/',response_class=HTMLResponse)
    @public('/index.html',response_class=HTMLResponse)
    def home(request:Request):return render(request,db.published(cfg.database))
    @public('/scrap-heart')
    def scrap_heart_redirect():return RedirectResponse('/scrap-heart/',status_code=308)
    @public('/icon-hop')
    def icon_hop_redirect():return RedirectResponse('/icon-hop/',status_code=308)
    @public('/stl')
    def stl_redirect():return RedirectResponse('/stl/',status_code=308)
    @public('/blog')
    def blog_redirect():return RedirectResponse('/blog/',status_code=308)
    @public('/index-trade.html')
    def trade():return FileResponse(ROOT/'index-trade.html',media_type='text/html')
    @public('/robots.txt')
    def robots():
        return PlainTextResponse(f'User-agent: *\nDisallow: /admin\nDisallow: /api/\n\nSitemap: {SITE_URL}/sitemap.xml\n')
    @public('/sitemap.xml')
    def sitemap():
        urls=''.join(f'  <url><loc>{SITE_URL}{path}</loc></url>\n' for path in SITEMAP_PATHS)
        return Response('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'+urls+'</urlset>\n',media_type='application/xml')
    @public('/healthz')
    def health():
        try:db.read_state(cfg.database)
        except Exception:return JSONResponse({'status':'unavailable'},status_code=503)
        return {'status':'ok','database':'ok','version':'1.0.0'}
    @public('/admin',response_class=HTMLResponse)
    def admin(request:Request):
        csrf=current(request)
        return templates.TemplateResponse(request=request,name='admin.html',context={'signed_in':bool(csrf)})
    @app.get('/admin/preview',response_class=HTMLResponse)
    def preview(request:Request):
        if not current(request):return RedirectResponse('/admin',status_code=303)
        return render(request,db.read_state(cfg.database)['draft'],True)
    @app.post('/api/admin/login')
    async def login(request:Request):
        origin=request.headers.get('origin')
        if request.headers.get('sec-fetch-site')=='cross-site' or origin and urlsplit(origin).netloc!=request.headers.get('host'):raise HTTPException(403,'Origin rejected')
        data=await payload(request)
        token,csrf=auth.authenticate(cfg.database,request.client.host,data.get('password',''),cfg.password_hash)
        if token=='limited':raise HTTPException(429,'Too many attempts; wait five minutes')
        if token=='invalid':raise HTTPException(401,'Incorrect password')
        old=request.cookies.get(COOKIE)
        if old:
            with db.connect(cfg.database) as c:c.execute('DELETE FROM sessions WHERE token_hash=?',(auth.token_hash(old),))
        response=JSONResponse({'csrf':csrf})
        response.set_cookie(COOKIE,token,max_age=28800,httponly=True,secure=cfg.secure_cookie,samesite='strict')
        return response
    @app.post('/api/admin/logout')
    def logout(request:Request):
        protect(request,True)
        with db.connect(cfg.database) as c:c.execute('DELETE FROM sessions WHERE token_hash=?',(auth.token_hash(request.cookies[COOKIE]),))
        response=JSONResponse({'ok':True});response.delete_cookie(COOKIE);return response
    @public('/api/blog/posts')
    def public_blog_posts():
        return {'items':blog.list_posts(cfg.database,include_drafts=False)}
    @app.post('/api/admin/blog/upload',status_code=201)
    async def admin_blog_upload(request:Request):
        protect_blog(request,True)
        ctype=(request.headers.get('content-type') or '').split(';')[0].strip().lower()
        ext_map={'image/jpeg':'.jpg','image/png':'.png','image/webp':'.webp','image/gif':'.gif'}
        ext=ext_map.get(ctype)
        if not ext:raise HTTPException(415,'Only JPEG, PNG, WebP, or GIF images are supported')
        raw=await request.body()
        if not raw or len(raw)>10485760:raise HTTPException(422,'Image must be 1 byte to 10 MB')
        stamp=datetime.now(timezone(timedelta(hours=8))).strftime('%Y%m%d-%H%M%S')
        name=f'{stamp}-{secrets.token_hex(4)}{ext}'
        media_dir.mkdir(parents=True,exist_ok=True)
        (media_dir/name).write_bytes(raw)
        return {'url':f'/blog-media/{name}'}
    @app.get('/api/admin/blog/posts')
    def admin_blog_list(request:Request):
        protect_blog(request)
        return {'items':blog.list_posts(cfg.database,include_drafts=True)}
    @app.post('/api/admin/blog/posts',status_code=201)
    async def admin_blog_create(request:Request):
        protect_blog(request,True);data=await payload(request)
        try:return {'item':blog.create_post(cfg.database,data)}
        except blog.InvalidBlogPost as e:raise HTTPException(422,str(e))
    @app.put('/api/admin/blog/posts/{post_id}')
    async def admin_blog_update(post_id:int,request:Request):
        protect_blog(request,True);data=await payload(request)
        try:return {'item':blog.update_post(cfg.database,post_id,data)}
        except KeyError:raise HTTPException(404,'Post not found')
        except blog.InvalidBlogPost as e:raise HTTPException(422,str(e))
    @app.delete('/api/admin/blog/posts/{post_id}')
    def admin_blog_delete(post_id:int,request:Request):
        protect_blog(request,True)
        try:blog.delete_post(cfg.database,post_id)
        except KeyError:raise HTTPException(404,'Post not found')
        return {'ok':True}
    @app.get('/api/admin/tokens')
    def admin_tokens_list(request:Request):
        protect(request)
        return {'items':blog.list_api_tokens(cfg.database)}
    @app.post('/api/admin/tokens',status_code=201)
    async def admin_tokens_create(request:Request):
        protect(request,True);data=await payload(request)
        try:raw,item=blog.create_api_token(cfg.database,data.get('name'))
        except ValueError as e:raise HTTPException(422,str(e))
        return {'token':raw,'item':item}
    @app.delete('/api/admin/tokens/{token_id}')
    def admin_tokens_revoke(token_id:int,request:Request):
        protect(request,True)
        try:blog.revoke_api_token(cfg.database,token_id)
        except KeyError:raise HTTPException(404,'Token not found')
        return {'ok':True}
    @app.get('/api/admin/content')
    def content(request:Request):
        csrf=protect(request)
        return dict(db.read_state(cfg.database),schema=SCHEMA,csrf=csrf)
    @app.put('/api/admin/draft')
    async def draft(request:Request):
        protect(request,True);data=await payload(request)
        return update('draft',data)
    @app.post('/api/admin/publish')
    async def publish(request:Request):
        protect(request,True);return update('publish',await payload(request))
    @app.post('/api/admin/restore')
    async def restore(request:Request):
        protect(request,True);return update('restore',await payload(request))
    def update(operation,data):
        try:return db.change(cfg.database,operation,data.get('revision'),data.get('content'),data.get('version_id'))
        except db.Conflict as e:raise HTTPException(409,str(e))
        except (InvalidContent,ValueError,TypeError) as e:raise HTTPException(422,str(e))
    return app
