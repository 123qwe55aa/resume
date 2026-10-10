"""Load the local .env without shell expansion, then serve on loopback."""
import os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));os.chdir(ROOT)
if (ROOT/'.env').exists():
    for line in (ROOT/'.env').read_text().splitlines():
        if line and not line.startswith('#'):
            key,value=line.split('=',1)
            if value.startswith("'") and value.endswith("'"):value=value[1:-1]
            os.environ.setdefault(key,value)
import uvicorn
if __name__=='__main__':uvicorn.run('app.main:create_app',factory=True,host='127.0.0.1',port=int(os.environ.get('PORT','8770')))
