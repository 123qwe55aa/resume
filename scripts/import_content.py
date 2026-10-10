"""Generate the initial seed/template from the untouched static homepage."""
import json,re
from pathlib import Path
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parents[1]

def extract():
    raw=(ROOT/'index.html').read_text()
    match=re.search(r'const translations = (\{.*?\n    \});',raw,re.S)
    translations=json.loads(re.sub(r"\b(zh|en):", r'"\1":', match[1]))
    # The original typing animation overrides dictionary footer.title. Preserve the visible text.
    translations['zh']['footer.title']='在线等，欢迎联系'
    translations['en']['footer.title']='Online now — reach out'
    soup=BeautifulSoup(raw,'html.parser')
    # These visible labels were never wired to the original translation dictionary.
    additions=[
        ('.footer-eyebrow','footer.eyebrow','CONTACT / RESUME / INFO','CONTACT / RESUME / INFO'),
        ('.footer-intro','footer.intro',None,'You can reach me by email, GitHub, or my website. Resume downloads and information are grouped below.'),
        ('.contact-card h3','footer.contact','联系方式','Contact details'),
        ('.resume-card h3','footer.downloads','简历下载','Resume downloads'),
        ('.other-card h3','footer.info','其他信息','Other information'),
        ('.resume-button.primary span','download.en.label','English Resume','English Resume'),
        ('.resume-button.primary em','download.en.action','Download PPTX','Download PPTX'),
        ('.resume-button:not(.primary) span','download.zh.label','中文简历','Chinese resume'),
        ('.resume-button:not(.primary) em','download.zh.action','下载 PPTX','Download PPTX'),
        ('a[href="https://cdn.tobyleons.xyz/blog/index.html"]','nav.blog','📖 精读','📖 Reading'),
    ]
    for selector,key,zh,en in additions:
        node=soup.select_one(selector);assert node,selector
        node['data-i18n']=key
        translations['zh'][key]=zh or node.get_text().strip();translations['en'][key]=en
    for node,key in zip(soup.select('.footer-tags span'),['footer.jiangmen','footer.dalian','footer.shenzhen','footer.ielts','footer.license','footer.materials','footer.operations']):
        node['data-i18n']=key
        if key=='footer.ielts':
            translations['zh'][key]=translations['en'][key]=node.text
    # Fixed contact values and legal text are editable copy; their destinations stay fixed.
    for i,node in enumerate(soup.select('.contact-list span, .contact-list strong, .footer-legal p, .footer-legal a')):
        key=f'contact.fixed.{i}';node['data-i18n']=key
        translations['zh'][key]=translations['en'][key]=node.get_text().strip()
    soup.select_one('#credentials article:nth-of-type(2) h3')['data-i18n']='footer.ielts'
    schema={k:{'rich':False,'group':k.split('.')[0]} for k in translations['zh']}
    assert set(translations['zh'])==set(translations['en'])
    for node in soup.select('[data-i18n]'):
        key=node['data-i18n'];schema[key]['rich']=node.get('data-i18n-html')=='true'
        node.clear();node.append("{{ content.translations.zh["+repr(key)+"]"+(' | safe' if schema[key]['rich'] else '')+" }}")
    downloads={}
    for locale,node in zip(['en','zh'],soup.select('.resume-button')):
        from urllib.parse import urlsplit,parse_qs,urlunsplit
        parts=urlsplit(node['href'])
        downloads[locale]={'url':urlunsplit(parts._replace(query='',fragment='')),'version':int(parse_qs(parts.query)['v'][0])}
        node['data-download']=locale;node['href']="{{ download_urls["+repr(locale)+"] }}"
    soup.title.string="{{ content.translations.zh['meta.title'] }}"
    style=soup.style;css=style.string;style.replace_with(soup.new_tag('link',rel='stylesheet',href='/static/site.css'))
    script=soup.find('script');js=str(script.string)
    js=re.sub(r'\s*const translations = \{.*?\n    \};','',js,count=1,flags=re.S)
    js=re.sub(r"const texts = \{.*?\};", "const texts = {zh: translations.zh['footer.title'], en: translations.en['footer.title']};", js, count=1,flags=re.S)
    js=js.replace("let currentLang = 'zh';", "let currentLang = document.documentElement.lang === 'en' ? 'en' : 'zh';")
    script.string='const translations = {{ content.translations | tojson }};'
    extra=soup.new_tag('script',src='/static/site.js');script.insert_after(extra)
    seed={'translations':translations,'downloads':downloads}
    return seed,schema,str(soup),css,js

if __name__=='__main__':
    seed,schema,template,css,js=extract()
    for path,value in [('app/seed.json',json.dumps(seed,ensure_ascii=False,indent=2)),('app/schema.json',json.dumps(schema,ensure_ascii=False,indent=2)),('app/templates/index.html',template),('app/static/site.css',css),('app/static/site.js',js)]:
        (ROOT/path).write_text(value.rstrip()+'\n')
    print(f'Extracted {len(schema)} bilingual keys, 2 download links; no database changed.')
