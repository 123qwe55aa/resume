import json
from urllib.parse import urlsplit,parse_qsl,urlencode,urlunsplit
import bleach
from app.config import ROOT
SCHEMA=json.loads((ROOT/'app/schema.json').read_text())

class InvalidContent(ValueError):pass

def validate_content(data):
    if not isinstance(data,dict) or set(data)!= {'translations','downloads'}:raise InvalidContent('Invalid content structure')
    languages=data['translations']
    if not isinstance(languages,dict) or set(languages)!= {'zh','en'}:raise InvalidContent('Both zh and en are required')
    for lang in ('zh','en'):
        values=languages[lang]
        if not isinstance(values,dict) or set(values)!=set(SCHEMA):raise InvalidContent('Translation keys must match the schema')
        for key,meta in SCHEMA.items():
            text=values[key]
            if not isinstance(text,str) or not text.strip() or len(text)>10000:raise InvalidContent(f'Invalid text: {lang}.{key}')
            if meta['rich'] and bleach.clean(text,tags=['strong','br'],attributes={},strip=True)!=text:
                raise InvalidContent(f'Only <strong> and <br> are allowed: {lang}.{key}')
    downloads=data['downloads']
    if not isinstance(downloads,dict) or set(downloads)!= {'zh','en'}:raise InvalidContent('Both downloads are required')
    for link in downloads.values():
        if not isinstance(link,dict) or set(link)!= {'url','version'}:raise InvalidContent('Invalid download')
        if type(link['version']) is not int or not 1<=link['version']<=999999999:raise InvalidContent('Version must be a positive integer')
        if not isinstance(link['url'],str) or len(link['url'])>2048:raise InvalidContent('Invalid download URL')
        p=urlsplit(link['url'])
        if p.scheme!='https' or p.netloc!='cdn.tobyleons.xyz' or not p.path.startswith('/general/') or not p.path.lower().endswith(('.pptx','.pdf')) or p.query or p.fragment or any(c.isspace() for c in link['url']):
            raise InvalidContent('Download must be an HTTPS CDN /general/ PDF or PPTX URL, without query or fragment')
    return data

def download_urls(data):
    return {lang:link['url']+'?'+urlencode({'v':link['version']}) for lang,link in data['downloads'].items()}

def alt_download_urls(data):
    out={}
    for lang,link in data['downloads'].items():
        u=link['url']
        if u.lower().endswith('.pdf'):
            alt=u[:-4]+'.pptx'
        elif u.lower().endswith('.pptx'):
            alt=u[:-5]+'.pdf'
        else:
            alt=u
        out[lang]=alt+'?'+urlencode({'v':link['version']})
    return out
