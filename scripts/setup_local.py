"""Create private local configuration without printing credentials."""
import getpass,os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.auth import hash_password
from app.config import ROOT

def main():
    target=ROOT/'.env'
    if target.exists():
        answer=input('Replace local .env and invalidate existing sessions? [y/N] ')
        if answer.lower()!='y':return
    password=getpass.getpass('New local admin password (at least 12 characters): ')
    if password!=getpass.getpass('Repeat password: '):raise SystemExit('Passwords do not match')
    encoded=hash_password(password)
    fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,'w') as out:out.write("ADMIN_PASSWORD_HASH='"+encoded+"'\nCOOKIE_SECURE=0\nALLOWED_HOSTS=127.0.0.1,localhost\nDATABASE_PATH=storage/site.sqlite3\n")
    target.chmod(0o600)
    # A new admin credential must invalidate old sessions.
    database=ROOT/'storage/site.sqlite3'
    if database.exists():
        from app.db import connect
        with connect(database) as c:c.execute('DELETE FROM sessions')
    print('Local configuration saved. Credentials were not printed. Run scripts/run.py.')
if __name__=='__main__':main()
