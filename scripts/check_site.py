"""Read-only HTTP smoke check for the homepage and preserved STL assets."""
import argparse,json
from urllib.request import urlopen
from bs4 import BeautifulSoup

def main():
    p=argparse.ArgumentParser();p.add_argument('url',nargs='?',default='http://127.0.0.1:8770');a=p.parse_args();base=a.url.rstrip('/')
    with urlopen(base+'/healthz',timeout=15) as r:assert r.status==200 and json.load(r)['database']=='ok'
    with urlopen(base+'/',timeout=15) as r:soup=BeautifulSoup(r.read(),'html.parser');assert r.status==200
    assert soup.select_one('[data-i18n="hero.title"]').text.strip()
    assert soup.select_one('a[href="/stl/"]')
    for lang in ('zh','en'):
        assert '?v=' in soup.select_one(f'[data-download="{lang}"]')['href']
    for path in ['/stl/','/stl/viewer.js','/stl/vendor/three.module.js','/stl/models/base_plate_layer1.stl','/admin']:
        with urlopen(base+path,timeout=15) as r:assert r.status==200
    print('PASS: health, homepage fields, download versions, admin, STL page/JS/model')
if __name__=='__main__':main()
