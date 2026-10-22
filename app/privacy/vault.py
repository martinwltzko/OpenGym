"""Public encryption keys on disk; decryption grants and private keys only in process memory."""
import contextvars
import json
import mimetypes
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from app.privacy.crypto import MAGIC,b64,header,open_envelope,private_key,public_key,scope_id,seal,unb64

viewer=contextvars.ContextVar('opengym_private_viewer',default=None)
LOCKED_TITLE='Geschützter Chat'


class Locked(ValueError):
    def __init__(self):super().__init__('Dieses Gespräch ist gesperrt. Bitte den PIN eingeben.')


class Vault:
    def __init__(self,root):
        self.root=Path(root).resolve();self.path=self.root/'data/privacy.sqlite3';self.path.parent.mkdir(parents=True,exist_ok=True)
        self.lock=threading.RLock();self.grants={};self.ttl=15*60
        with self.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS protected_chats(scope TEXT PRIMARY KEY, config TEXT NOT NULL,pending INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS protected_files(path TEXT PRIMARY KEY,scope TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS protected_jobs(id TEXT PRIMARY KEY,scope TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS protection_labels(scope TEXT PRIMARY KEY,name TEXT NOT NULL,cover TEXT,cover_status TEXT,cover_error TEXT,cover_job TEXT);
                CREATE TABLE IF NOT EXISTS protection_attempts(scope TEXT PRIMARY KEY,count INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS protected_caches(path TEXT PRIMARY KEY,scope TEXT NOT NULL);
            ''')
            if 'pending' not in [row[1] for row in db.execute('PRAGMA table_info(protected_chats)')]:
                db.execute('ALTER TABLE protected_chats ADD COLUMN pending INTEGER NOT NULL DEFAULT 0')

    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path,timeout=10)
        try:
            with db:yield db
        finally:db.close()

    def config(self,scope):
        scope_id(scope)
        with self.connect() as db:row=db.execute('SELECT config FROM protected_chats WHERE scope=?',(scope,)).fetchone()
        return json.loads(row[0]) if row else None

    def protected(self,scope):return self.config(scope) is not None

    def create(self,scope,config,pending=False):
        scope_id(scope);public_key(config.get('public_key'))
        if set(config)-{'pin_digits'}!= {'public_key','wrapped_private','salt','nonce','iterations','scheme'} or config.get('pin_digits',4)!=4 or config['scheme']!='PBKDF2-SHA256/AES-256-GCM/RSA-OAEP-256':raise ValueError('Unbekannte PIN-Verschlüsselung.')
        if config['iterations']!=600000 or len(unb64(config['salt']))!=16 or len(unb64(config['nonce']))!=12 or not 1000<len(unb64(config['wrapped_private']))<10000:raise ValueError('Ungültige PIN-Konfiguration.')
        with self.connect() as db:
            if db.execute('SELECT 1 FROM protected_chats WHERE scope=?',(scope,)).fetchone():raise ValueError('Dieses Gespräch ist bereits geschützt.')
            db.execute('INSERT INTO protected_chats(scope,config,pending) VALUES (?,?,?)',(scope,json.dumps(config),int(pending)))

    def complete(self,scope):
        with self.connect() as db:db.execute('UPDATE protected_chats SET pending=0 WHERE scope=?',(scope,))

    def label(self,scope):
        with self.connect() as db:
            row=db.execute('SELECT name,cover,cover_status,cover_error FROM protection_labels WHERE scope=?',(scope,)).fetchone()
        return {'public_name':row[0] if row else None,'cover_url':'/api/privacy/covers/'+row[1] if row and row[1] else None,
                'cover_file':row[1] if row else None,'cover_status':row[2] if row else None,'cover_error':row[3] if row else None}

    def public(self,scope):
        config=self.config(scope)
        with self.connect() as db:row=db.execute('SELECT pending FROM protected_chats WHERE scope=?',(scope,)).fetchone()
        with self.connect() as db:attempt=db.execute('SELECT count FROM protection_attempts WHERE scope=?',(scope,)).fetchone()
        return {'scope':scope,'protected':bool(config),'locked':bool(config and not self.allowed(scope)),'config':config,'pending':bool(row and row[0]),
                'attempts_remaining':max(0,3-(attempt[0] if attempt else 0)),**self.label(scope)}

    def grant(self,scope,encoded_key):
        session=viewer.get()
        if not session:raise Locked()
        config=self.config(scope)
        if not config:raise ValueError('Dieses Gespräch ist nicht geschützt.')
        key=private_key(encoded_key,config['public_key'])
        with self.lock:self.grants[(session,scope)]=(time.monotonic()+self.ttl,key)

    def allowed(self,scope):
        if not self.protected(scope):return True
        session=viewer.get()
        with self.lock:
            row=self.grants.get((session,scope))
            if row and row[0]>time.monotonic():return True
            self.grants.pop((session,scope),None)
        return False

    def require(self,scope):
        if not self.allowed(scope):raise Locked()

    def key(self,scope,background=False):
        with self.lock:
            now=time.monotonic()
            for pair,(expires,key) in list(self.grants.items()):
                if expires<=now:self.grants.pop(pair,None);continue
                if pair[1]==scope and (background or pair[0]==viewer.get()):return key
        raise Locked()

    def revoke(self,scope):
        with self.lock:self.grants.pop((viewer.get(),scope),None)

    def any_key(self,scope):
        try:self.key(scope,True);return True
        except Locked:return False

    def expire(self):
        with self.lock:
            now=time.monotonic()
            for pair,(expires,_) in list(self.grants.items()):
                if expires<=now:self.grants.pop(pair,None)

    def seal(self,scope,raw,mime='application/octet-stream'):
        config=self.config(scope)
        return seal(raw,scope,config['public_key'],mime) if config else raw

    def open(self,scope,raw,background=False):
        self.require(scope) if not background else None
        return open_envelope(raw,scope,self.key(scope,background)) if raw.startswith(MAGIC) else raw

    def relative(self,path):
        path=Path(path).resolve();outputs=(self.root/'outputs').resolve()
        if not path.is_relative_to(outputs) or path==outputs:raise ValueError('Ungültiger privater Ausgabepfad.')
        return path.relative_to(self.root).as_posix()

    def cache_path(self,path):
        path=Path(path).resolve();base=(self.root/'inference').resolve()
        allowed=[base/'MOSS/cache/live-previews',base/'MOSS/cache/moss-runs',base/'Qwen-Image/cache/live-previews']
        import re
        if not path.is_relative_to(base) or path.parent not in [item.resolve() for item in allowed] or not re.fullmatch('[a-f0-9-]{32,36}',path.name):raise ValueError('Ungültiger Vorschaupfad.')
        return path

    def register_cache(self,path,scope):
        path=self.cache_path(path).relative_to(self.root).as_posix();scope_id(scope)
        with self.connect() as db:
            other=db.execute('SELECT scope FROM protected_caches WHERE path=?',(path,)).fetchone()
            if other and other[0]!=scope:raise ValueError('Die Vorschau gehört zu einem anderen Bereich.')
            db.execute('INSERT OR REPLACE INTO protected_caches VALUES (?,?)',(path,scope))

    def register_file(self,path,scope):
        path=self.relative(path);scope_id(scope)
        with self.connect() as db:
            other=db.execute('SELECT scope FROM protected_files WHERE path=?',(path,)).fetchone()
            if other and other[0]!=scope:raise ValueError('Medium gehört zu einem anderen privaten Gespräch.')
            db.execute('INSERT OR REPLACE INTO protected_files VALUES (?,?)',(path,scope))

    def scope_for(self,path):
        try:relative=self.relative(path)
        except ValueError:return None
        with self.connect() as db:row=db.execute('SELECT scope FROM protected_files WHERE path=?',(relative,)).fetchone()
        return row[0] if row else None

    def write(self,path,scope,raw,mime=None):
        path=Path(path);self.register_file(path,scope)
        encoded=self.seal(scope,raw,mime or mimetypes.guess_type(path.name)[0] or 'application/octet-stream')
        temporary=path.with_name(path.name+'.vault.tmp');temporary.write_bytes(encoded);temporary.replace(path)

    def encrypt_file(self,path,scope):
        path=Path(path);self.register_file(path,scope)
        if not path.is_file():return
        raw=path.read_bytes()
        if raw.startswith(MAGIC):
            if header(raw)[0]['scope']!=scope:raise ValueError('Ungültige Zuordnung des verschlüsselten Mediums.')
            return
        self.write(path,scope,raw)

    def read(self,path,background=False):
        path=Path(path);scope=self.scope_for(path)
        if scope and not background:self.require(scope)
        raw=path.read_bytes()
        return self.open(scope,raw,background) if scope else raw

    def json(self,path,background=False):return json.loads(self.read(path,background))

    def pack_chat(self,conversation,prefix):
        scope=prefix+':'+conversation['id']
        if not self.protected(scope):return conversation
        if conversation.get('_private_locked'):return conversation
        raw=json.dumps(conversation,ensure_ascii=False).encode('utf-8')
        return {'id':conversation['id'],'title':LOCKED_TITLE,'updated_at':conversation['updated_at'],
            'created_at':conversation.get('created_at',conversation['updated_at']),'model':'Privat','messages':[],
            'private':True,'_private_locked':True,'sealed':b64(self.seal(scope,raw,'application/json'))}

    def unpack_chat(self,record,prefix):
        if not record.get('sealed'):return record
        scope=prefix+':'+record['id'];self.require(scope)
        result=json.loads(self.open(scope,unb64(record['sealed'],maximum=200000000)))
        result['private']=True;return result

    def register_job(self,identity,scope):
        if identity and self.protected(scope):
            with self.connect() as db:db.execute('INSERT OR REPLACE INTO protected_jobs VALUES (?,?)',(identity,scope))

    def job_scope(self,identity):
        with self.connect() as db:row=db.execute('SELECT scope FROM protected_jobs WHERE id=?',(identity,)).fetchone()
        return row[0] if row else None

    def filter_job(self,job):
        scope=self.job_scope(job.get('id'))
        if scope and not self.allowed(scope):
            job.update(prompt=LOCKED_TITLE,description='Geschützter Auftrag',preview=None,results={},items=[])
        for entry in job.get('queue',[]):
            scope=self.job_scope(entry['id'])
            if scope and not self.allowed(scope):entry.update(prompt=LOCKED_TITLE,items=[])
        for result in job.get('results',{}).values():
            for key in ('images','files'):
                result[key]=[path for path in result.get(key,[]) if not self.scope_for(path) or self.allowed(self.scope_for(path))]
        return job

    def forget(self,scope):
        name=self.label(scope).get('cover_file')
        if name:
            import re
            if re.fullmatch('[a-f0-9]{32}-[a-f0-9]{12}\\.webp',name):
                base=(self.root/'outputs/privacy-covers').resolve();path=(base/name).resolve()
                if path.parent==base and path.is_relative_to((self.root/'outputs').resolve()):path.unlink(missing_ok=True)
        with self.connect() as db:
            db.execute('DELETE FROM protection_labels WHERE scope=?',(scope,));db.execute('DELETE FROM protection_attempts WHERE scope=?',(scope,));db.execute('DELETE FROM protected_caches WHERE scope=?',(scope,))
            db.execute('DELETE FROM protected_files WHERE scope=?',(scope,));db.execute('DELETE FROM protected_jobs WHERE scope=?',(scope,))
            db.execute('DELETE FROM protected_chats WHERE scope=?',(scope,))
        with self.lock:
            for pair in list(self.grants):
                if pair[1]==scope:self.grants.pop(pair)
