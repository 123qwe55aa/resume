import json,re
from urllib.parse import urlsplit,parse_qsl,urlencode,urlunsplit
import bleach
from app.config import ROOT
SCHEMA=json.loads((ROOT/'app/schema.json').read_text())

# Interface text that ships with the code. It is deliberately not part of SCHEMA:
# validate_content() requires an exact key match, so new schema keys would make
# every version already stored in the production database unpublishable.
UI={
    'zh':{'ui.skip':'跳到主要内容','ui.language':'语言','ui.menu':'菜单','ui.nav':'主导航','ui.lab':'实验室','ui.blog':'博客',
          'ui.hero_pdf':'下载 PDF 简历','ui.hero_file':'下载简历',
          'ui.dialog.eyebrow':'简历格式','ui.dialog.close':'关闭','ui.dialog.title.zh':'下载中文简历','ui.dialog.title.en':'下载英文简历',
          'ui.dialog.desc':'请选择需要的简历文件格式：','ui.dialog.pdf':'排版固定 · 推荐直接阅读与投递','ui.dialog.pptx':'PowerPoint 原稿 · 方便二次编辑'},
    'en':{'ui.skip':'Skip to main content','ui.language':'Language','ui.menu':'Menu','ui.nav':'Main navigation','ui.lab':'Lab','ui.blog':'Blog',
          'ui.hero_pdf':'Download PDF resume','ui.hero_file':'Download resume',
          'ui.dialog.eyebrow':'Resume format','ui.dialog.close':'Close','ui.dialog.title.zh':'Download Chinese resume','ui.dialog.title.en':'Download English resume',
          'ui.dialog.desc':'Choose a file format:','ui.dialog.pdf':'Fixed layout · best for viewing & sharing','ui.dialog.pptx':'Editable PowerPoint source'},
}

# Only text the homepage template actually shows is sent to visitors. Retired
# entries stay in the database and admin, but not in the public payload.
_template=(ROOT/'app/templates/index.html').read_text()
POINT_KEYS=set(re.findall(r'data-i18n-points="([^"]+)"',_template))
TEXT_KEYS=(set(re.findall(r'data-i18n="([^"]+)"',_template))&set(SCHEMA))|{'meta.title'}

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

def split_points(text):
    """Split prose into sentences and semicolon clauses for bullet display. No wording is dropped."""
    parts=re.split(r'\n+|(?<=[。！？；])\s*|(?<=;)\s+|(?<!e\.g\.)(?<!i\.e\.)(?<!vs\.)(?<=[.!?])\s+(?=[A-Z])',text)
    return [part.strip() for part in parts if part.strip()]

def public_translations(data):
    return {lang:{'text':{**{k:v for k,v in values.items() if k in TEXT_KEYS},**UI[lang]},
                  'points':{k:split_points(values[k]) for k in sorted(POINT_KEYS)}}
            for lang,values in data['translations'].items()}

def hero_downloads(data):
    """Hero button per language: the configured file, labelled PDF only if it is one.

    alt_download_urls() guesses a sibling file by swapping the extension; that file
    may not exist, so the most prominent link on the page must not rely on it.
    """
    return {lang:{'url':url,'label':'ui.hero_pdf' if data['downloads'][lang]['url'].lower().endswith('.pdf') else 'ui.hero_file'}
            for lang,url in download_urls(data).items()}

def phone_href(data):
    """tel: link for the displayed phone number, or None when it is not a number."""
    text=data['translations']['zh']['contact.fixed.7']
    if not re.fullmatch(r'[+\d\s()-]+',text):return None
    digits=re.sub(r'\D','',text)
    if not 5<=len(digits)<=15:return None
    if text.strip().startswith('+'):return 'tel:+'+digits
    return 'tel:'+('+86' if re.fullmatch(r'1\d{10}',digits) else '')+digits
