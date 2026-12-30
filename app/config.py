import os
from dataclasses import dataclass,field
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
# Canonical public origin for SEO URLs; never derived from the request Host.
SITE_URL='https://tobyleons.xyz'

@dataclass
class Settings:
    database:Path=field(default_factory=lambda:Path(os.environ.get('DATABASE_PATH',ROOT/'storage/site.sqlite3')))
    password_hash:str=field(default_factory=lambda:os.environ.get('ADMIN_PASSWORD_HASH',''))
    secure_cookie:bool=field(default_factory=lambda:os.environ.get('COOKIE_SECURE','1')=='1')
    allowed_hosts:list=field(default_factory=lambda:os.environ.get('ALLOWED_HOSTS','localhost,127.0.0.1').split(','))
    def validate(self):
        from app.auth import valid_hash
        if not valid_hash(self.password_hash):raise ValueError('ADMIN_PASSWORD_HASH is missing or invalid. Run scripts/setup_local.py.')
        if not self.allowed_hosts or '*' in self.allowed_hosts:raise ValueError('Set explicit ALLOWED_HOSTS')
