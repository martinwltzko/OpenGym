"""Opt-in protection lifecycle. Existing conversations are never protected without a user action."""
import json
import re
import uuid
import shutil
import threading
from pathlib import Path

from app.privacy.crypto import MAGIC,private_key,scope_id
from app.privacy.vault import LOCKED_TITLE


class PrivacyService:
    def __init__(self,studio,vault):
        self.studio,self.vault=studio,vault
        from app.privacy.folders import FolderPrivacy
        self.folders=FolderPrivacy(studio,vault)
        from app.privacy.management import ProtectionManagement
        self.management=ProtectionManagement(self)
        vault.delete_handler=self.delete

    def expire(self):
        self.vault.expire()
        with self.vault.connect() as db:pending=[row[0] for row in db.execute('SELECT scope FROM protection_attempts WHERE count>=3')]
        for scope in pending:
            try:self.delete(scope)
            except (ValueError,OSError,RuntimeError):pass
        with self.vault.connect() as db:scopes=[row[0] for row in db.execute('SELECT scope FROM protected_chats')]
        with self.studio.jobs.lock:
            for scope in scopes:
                if self.vault.any_key(scope):continue
                if any(self.vault.job_scope(job.get('id'))==scope for job in
                    ([self.studio.jobs.state] if self.studio.jobs.state['active'] else [])+self.studio.jobs.state.get('queue',[])):continue
                prefix,identity=scope.split(':')
                if prefix=='space':continue
                if prefix=='chat':service=self.studio.chat;chats=service.conversations
                else:
                    plugin=self.studio.plugins.loaded.get('roleplay')
                    if not plugin:continue
                    service=plugin['service'];chats=service.chats
                with service.lock:
                    if identity in chats and not chats[identity].get('_private_locked'):
                        chats[identity]=service.store.one(identity)
                        if prefix=='roleplay':service.memories[identity]={'through':0,'compaction':{'state':'locked'}}
                        if hasattr(service,'revision'):service.revision=uuid.uuid4().hex

    def start(self):
        def watch():
            while True:
                threading.Event().wait(15)
                try:self.expire()
                except Exception:
                    # Never print potentially sensitive exception bodies to the backend log.
                    import logging
                    logging.warning('Private conversation expiry will retry.')
        threading.Thread(target=watch,daemon=True,name='private-chat-expiry').start()

    def target(self,scope):
        scope_id(scope);prefix,identity=scope.split(':')
        service=self.studio.chat if prefix=='chat' else self.studio.plugins.active('roleplay')['service']
        chats=service.conversations if prefix=='chat' else service.chats
        if identity not in chats:raise ValueError('Gespräch nicht verfügbar.')
        return prefix,identity,service,chats

    def public(self,scope):
        scope_id(scope)
        if scope.startswith('space:'):
            self.folders.target(scope)
            return self.vault.public(scope)
        self.target(scope)
        return self.vault.public(scope)

    def index(self):
        with self.vault.connect() as db:
            scopes=[row[0] for row in db.execute('SELECT scope FROM protected_chats')]
        with self.vault.connect() as db:
            files=[{'path':path,'scope':scope} for path,scope in db.execute('SELECT path,scope FROM protected_files') if self.vault.allowed(scope)]
        return {'chats':[self.vault.public(scope) for scope in scopes],'files':files}

    def files(self,scope,chat,directory):
        root=self.vault.root;paths=set();assets=set()
        database=root/'data/opengym.sqlite3'
        from app.gallery_groups import GalleryGroups
        groups=GalleryGroups(database)
        with groups.store.connect() as db:
            ownership=dict(db.execute('SELECT image,scope FROM gallery_chat_assets'))
            assets.update(asset for asset,owner in ownership.items() if owner==scope)
        for message in chat['messages']:
            for request in message.get('requests',[]):
                if request.get('asset') and ownership.get(request['asset'],scope)==scope:assets.add(request['asset'])
                token=request.get('id')
                if isinstance(token,str) and re.fullmatch('[0-9a-f]{32}',token):
                    paths.update(directory/(token+suffix) for suffix in ('.png','.wav','.meta'))
                    # Include a cancelled publication that never reached the ownership ledger.
                    for model in ('MOSS','Qwen-Image','TTS'):
                        for sidecar in (root/'outputs'/model).glob('*_'+token+'_*.meta'):
                            self.vault.relative(sidecar)
                            try:record=json.loads(sidecar.read_text(encoding='utf-8'))
                            except (OSError,ValueError):continue
                            if record.get('owner',{}).get('scope')==scope:assets.add(model+'/'+sidecar.with_suffix('.wav' if model=='TTS' else '.png').name)
        for asset in assets:
            parts=str(asset).split('/')
            if len(parts)!=2 or parts[0] not in ('MOSS','Qwen-Image','TTS') or not re.fullmatch(r'[A-Za-z0-9_-]+\.'+('wav' if parts[0]=='TTS' else 'png'),parts[1]):continue
            path=root/'outputs'/asset;paths.update((path,path.with_suffix('.meta')))
        # The identity never contains a user-controlled path.
        identity=scope.split(':')[1]
        suffixes=('.md','.meta','.tmp','.md.tmp') if scope.startswith('chat:') else ('.memory.json','.memory.tmp')
        paths.update(directory/(identity+suffix) for suffix in suffixes)
        from app.thumbnails import ThumbnailStore
        thumbnails=ThumbnailStore(database,root/'outputs')
        records=thumbnails.records()
        for asset in assets:
            record=records.get(asset)
            if record and record.get('file'):paths.add(thumbnails.directory/record['file'])
        # Validate every target before writing; directory links cannot escape outputs.
        for path in paths:self.vault.relative(path)
        return paths,groups

    def clear_previews(self,chat):
        tokens={request['id'] for message in chat['messages'] for request in message.get('requests',[])
            if isinstance(request.get('id'),str) and re.fullmatch('[a-f0-9]{32}',request['id'])}
        for relative in ('inference/MOSS/cache/live-previews','inference/MOSS/cache/moss-runs'):
            base=(self.vault.root/relative).resolve()
            if not base.is_relative_to((self.vault.root/'inference').resolve()):raise ValueError('Ungültiger Vorschaupfad.')
            for token in tokens:
                folder=base/token
                if folder.exists():
                    if folder.resolve().parent!=base:raise ValueError('Verknüpfte Vorschauordner werden nicht verändert.')
                    shutil.rmtree(folder)

    def finish_files(self,scope,chat,service,directory):
        paths,groups=self.files(scope,chat,directory)
        for path in paths:self.vault.register_file(path,scope)
        for path in paths:self.vault.encrypt_file(path,scope)
        self.clear_previews(chat)
        with groups.store.connect() as db:
            db.execute('UPDATE gallery_groups SET name=? WHERE id IN (SELECT group_id FROM gallery_chat_groups WHERE scope=?)',(LOCKED_TITLE,scope))
            db.execute('UPDATE gallery_chat_groups SET title=? WHERE scope=?',(LOCKED_TITLE,scope))
            private_images=[path.relative_to(self.vault.root/'outputs').as_posix() for path in paths if path.suffix in ('.png','.wav')]
            db.executemany('UPDATE gallery_groups SET name=? WHERE id IN (SELECT group_id FROM gallery_members WHERE image=?)',[(LOCKED_TITLE,asset) for asset in private_images])
        service.store.compact_storage()
        if groups.store.path.resolve()!=service.store.path.resolve():groups.store.compact_storage()
        self.vault.complete(scope)

    def delete(self,scope):return self.management.delete(scope)

    def failure(self,scope):return self.management.failure(scope)

    def presentation(self,scope,value):
        scope_id(scope)
        with self.management.lock:return self.management.save(scope,value)

    def protect(self,scope,config,key,presentation=None):
        options=self.management.options(presentation)
        with self.management.lock:
            result=self._protect(scope,config,key)
            result.update(self.management.save(scope,options))
            return result

    def _protect(self,scope,config,key):
        scope_id(scope)
        if not isinstance(config,dict):raise ValueError('PIN-Konfiguration fehlt.')
        private_key(key,config.get('public_key'))  # verify possession before changing any stored data
        if scope.startswith('space:'):return self.folders.protect(scope,config,key)
        prefix,identity,service,chats=self.target(scope)
        with self.studio.jobs.lock,service.lock:
            if self.studio.jobs.state['active'] or self.studio.jobs.waiting:raise ValueError('Bitte die laufenden Aufgaben zuerst abschließen oder stoppen.')
            chat=chats[identity]
            if chat.get('temporary'):raise ValueError('Temporäre Chats benötigen keinen gespeicherten PIN-Schutz.')
            directory=service.directory if prefix=='chat' else service.context.outputs
            paths,groups=self.files(scope,chat,directory)
            if self.vault.protected(scope):raise ValueError('Dieses Gespräch ist bereits geschützt.')
            if any(self.vault.scope_for(path) not in (None,scope) for path in paths):
                raise ValueError('Ein zugehöriges Medium ist bereits separat geschützt. Dessen PIN-Schutz bitte zuerst entfernen.')
            self.vault.create(scope,config,pending=True);self.vault.grant(scope,key)
            for path in paths:self.vault.register_file(path,scope)
            chat['private']=True
            if prefix=='chat':service._save(identity)
            else:service.save(identity)
            self.finish_files(scope,chat,service,directory)
            # Old finished job prompts may contain the conversation's title or first message.
            identities={r.get('job_id') for m in chat['messages'] for r in m.get('requests',[])}
            identities.update(message.get('job_id') for message in chat['messages'])
            previous=self.studio.jobs.state
            if previous.get('prompt') in {chat['title'],*(message['content'] for message in chat['messages'] if message.get('role')=='user')}:
                identities.add(previous.get('id'))
            if prefix=='chat' and service.active_conversation==identity:identities.add(service.active_job)
            if prefix=='roleplay':identities.update((chat.get('reply_job'),service.memories[identity]['compaction'].get('job_id')))
            for job_id in identities:self.vault.register_job(job_id,scope)
            if self.studio.jobs.state['id'] in identities:
                self.studio.jobs.state.update(prompt=LOCKED_TITLE,preview=None)
                self.studio.jobs._save()
            if hasattr(service,'revision'):service.revision=uuid.uuid4().hex
        return {'protected':True,'scope':scope}

    def unlock(self,scope,key):
        with self.management.lock:
            if self.vault.public(scope)['attempts_remaining']==0:
                self.delete(scope);raise ValueError('Nach drei falschen PIN-Eingaben gelöscht.')
            result=self._unlock(scope,key)
            self.management.reset(scope)
            return result

    def _unlock(self,scope,key):
        scope_id(scope)
        if scope.startswith('space:'):return self.folders.unlock(scope,key)
        prefix,identity,service,chats=self.target(scope)
        with self.studio.jobs.lock,service.lock:
            if self.vault.public(scope)['pending'] and (self.studio.jobs.state['active'] or self.studio.jobs.waiting):
                raise ValueError('Bitte laufende Aufgaben abschließen, bevor die unterbrochene Verschlüsselung fortgesetzt wird.')
            self.vault.grant(scope,key)
            # A second device must not replace objects held by a running reply/image task.
            if chats[identity].get('_private_locked'):
                chats[identity]=service.store.one(identity,unlock=True)
                if prefix=='roleplay':service.memories[identity]=self.vault.json(service.path(identity))
            if self.vault.public(scope)['pending']:
                chats[identity]['private']=True
                if prefix=='chat':service._save(identity)
                else:service.save(identity)
                self.finish_files(scope,chats[identity],service,service.directory if prefix=='chat' else service.context.outputs)
            if hasattr(service,'revision'):service.revision=uuid.uuid4().hex
        return {'unlocked':True,'scope':scope}

    def lock(self,scope):
        scope_id(scope)
        if scope.startswith('space:'):return self.folders.lock(scope)
        prefix,identity,service,chats=self.target(scope)
        with self.studio.jobs.lock,service.lock:
            self.vault.revoke(scope)
            jobs=[self.studio.jobs.state,*self.studio.jobs.state.get('queue',[])]
            running=any((job.get('active') or job.get('queued_at')) and self.vault.job_scope(job.get('id'))==scope for job in jobs)
            if not self.vault.any_key(scope) and not running:
                chats[identity]=service.store.one(identity)
                if prefix=='roleplay':service.memories[identity]={'through':0,'compaction':{'state':'locked'}}
            if hasattr(service,'revision'):service.revision=uuid.uuid4().hex
        return {'locked':True,'scope':scope}

    def unprotect(self,scope):
        scope_id(scope)
        if scope.startswith('space:'):return self.folders.unprotect(scope)
        prefix,identity,service,chats=self.target(scope);self.vault.require(scope)
        with self.studio.jobs.lock,service.lock:
            if self.studio.jobs.state['active'] or self.studio.jobs.waiting:raise ValueError('Bitte die laufenden Aufgaben zuerst abschließen oder stoppen.')
            with self.vault.connect() as db:paths=[self.vault.root/row[0] for row in db.execute('SELECT path FROM protected_files WHERE scope=?',(scope,))]
            # Validate and authenticate all files before changing any of them.
            for path in paths:
                self.vault.relative(path)
                if path.is_file():self.vault.read(path)
            for path in paths:
                if path.is_file():
                    raw=self.vault.read(path);temporary=path.with_name(path.name+'.vault.tmp');temporary.write_bytes(raw);temporary.replace(path)
            self.vault.forget(scope);chats[identity].pop('private',None)
            if prefix=='chat':service._save(identity)
            else:service.save(identity)
            if hasattr(service,'revision'):service.revision=uuid.uuid4().hex
        return {'protected':False,'scope':scope}
