"""Consistent SQLite backup and offline restore; never overwrite a database."""
import argparse,sqlite3
from pathlib import Path

def backup(source,target):
    source=Path(source);target=Path(target)
    if not source.is_file():raise ValueError('Source database does not exist')
    if target.exists():raise ValueError('Target already exists; use a new filename')
    target.parent.mkdir(parents=True,exist_ok=True)
    src=sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True)
    out=sqlite3.connect(target)
    try:
        src.backup(out)
        out.execute('PRAGMA journal_mode=DELETE')
    finally:
        out.close();src.close()
    target.chmod(0o600)

def restore(source,target):
    backup(source,target)
    c=sqlite3.connect(target)
    try:
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        c.execute('DELETE FROM sessions');c.execute('DELETE FROM login_attempts');c.commit()
    finally:c.close()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('operation',choices=['backup','restore']);p.add_argument('source',type=Path);p.add_argument('target',type=Path)
    a=p.parse_args();(backup if a.operation=='backup' else restore)(a.source,a.target)
    print('Completed. Restore requires a stopped app and a new target path.')
