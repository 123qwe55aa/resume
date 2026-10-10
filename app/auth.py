import hashlib,hmac,secrets,time
from app.db import connect
ITERATIONS=600000

def hash_password(password):
    if len(password)<12:raise ValueError('Use at least 12 characters')
    salt=secrets.token_hex(16)
    digest=hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),ITERATIONS).hex()
    return f'pbkdf2_sha256${ITERATIONS}${salt}${digest}'

def valid_hash(value):
    try:
        name,count,salt,digest=value.split('$')
        return name=='pbkdf2_sha256' and 200000<=int(count)<=2000000 and len(bytes.fromhex(salt))==16 and len(bytes.fromhex(digest))==32
    except (ValueError,AttributeError):return False

def verify_password(password,encoded):
    name,count,salt,digest=encoded.split('$')
    if not isinstance(password,str) or len(password)>1024:return False
    actual=hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),int(count)).hex()
    return hmac.compare_digest(actual,digest)

def token_hash(token):return hashlib.sha256(token.encode()).hexdigest()

def session(path,token):
    if not token or len(token)>256:return None
    with connect(path) as c:
        r=c.execute('SELECT csrf FROM sessions WHERE token_hash=? AND expires>?',(token_hash(token),time.time())).fetchone()
    return r['csrf'] if r else None

def authenticate(path,ip,password,encoded):
    now=time.time()
    with connect(path) as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute('DELETE FROM login_attempts WHERE happened<?',(now-300,))
        if c.execute('SELECT COUNT(*) FROM login_attempts WHERE ip=?',(ip,)).fetchone()[0]>=10:return 'limited',None
        c.execute('INSERT INTO login_attempts VALUES(?,?)',(ip,now))
    if not verify_password(password,encoded):return 'invalid',None
    token=secrets.token_urlsafe(32);csrf=secrets.token_urlsafe(32)
    with connect(path) as c:
        c.execute('DELETE FROM sessions WHERE expires<?',(now,))
        c.execute('DELETE FROM login_attempts WHERE ip=?',(ip,))
        c.execute('INSERT INTO sessions VALUES(?,?,?)',(token_hash(token),csrf,now+28800))
    return token,csrf

def sync_credentials(path,encoded):
    fingerprint=hashlib.sha256(encoded.encode()).hexdigest()
    with connect(path) as c:
        c.execute('BEGIN IMMEDIATE')
        old=c.execute('SELECT credential_fingerprint FROM auth_config WHERE id=1').fetchone()
        if not old or old[0]!=fingerprint:
            c.execute('DELETE FROM sessions')
            c.execute('INSERT OR REPLACE INTO auth_config VALUES(1,?)',(fingerprint,))
