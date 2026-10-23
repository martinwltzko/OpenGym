"""Spaces folder protection uses the same browser-held keys as private chats."""
import json
from pathlib import Path
from app.privacy.crypto import scope_id
from app.privacy.vault import Locked


TITLE = 'Geschützter Ordner'


class FolderPrivacy:
    def __init__(self, studio, vault):
        from app.gallery_groups import GalleryGroups
        self.studio, self.vault = studio, vault
        self.groups = GalleryGroups(vault.root / 'data/opengym.sqlite3')
        with vault.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS protected_folders(scope TEXT PRIMARY KEY, payload BLOB NOT NULL)')

    def target(self, scope):
        scope_id(scope)
        if not scope.startswith('space:'):raise ValueError('Ungültiger Ordner.')
        with self.groups.store.connect() as db:
            row=db.execute('SELECT name FROM gallery_groups WHERE id=?',(scope[6:],)).fetchone()
        if not row:raise ValueError('Ordner nicht verfügbar.')
        return row[0]

    def detail(self, identity):
        scope='space:'+identity
        if not self.vault.protected(scope):return None
        with self.vault.connect() as db:
            row=db.execute('SELECT payload FROM protected_folders WHERE scope=?',(scope,)).fetchone()
        detail={'scope':scope,'private':True,'locked':not self.vault.allowed(scope),'name':TITLE}
        with self.groups.store.connect() as db:
            marker=db.execute('SELECT kind FROM gallery_private_groups WHERE group_id=?',(identity,)).fetchone()
        detail['kind']=marker[0] if marker else 'images'
        if not detail['locked'] and row:detail.update(json.loads(self.vault.open(scope,row[0])))
        label=self.vault.label(scope);detail.update(label)
        if label.get('public_name'):detail['name']=label['public_name']
        return detail

    def metadata(self, scope, value):
        with self.vault.connect() as db:
            db.execute('INSERT OR REPLACE INTO protected_folders VALUES (?,?)',
                       (scope,self.vault.seal(scope,json.dumps(value,ensure_ascii=False).encode(),'application/json')))

    def paths(self, identity):
        from app.gallery_groups import GalleryGroups
        from app.thumbnails import ThumbnailStore
        with self.groups.store.connect() as db:
            assets=[row[0] for row in db.execute('SELECT image FROM gallery_members WHERE group_id=?',(identity,))]
        paths=set(); jobs=set(); archives=set(); previews=set(); kind='images'
        thumbnails=ThumbnailStore(self.vault.root/'data/opengym.sqlite3',self.vault.root/'outputs')
        records=thumbnails.records()
        for asset in assets:
            path=GalleryGroups.validate_image(asset)
            kind=GalleryGroups.kind(path)
            paths.update((path,path.with_suffix('.meta')))
            existing=self.vault.scope_for(path)
            if existing and existing!='space:'+identity:
                raise ValueError('Dieser Ordner enthält bereits separat geschützte Medien. Deren bestehenden PIN-Schutz bitte zuerst entfernen.')
            if existing in (None,'space:'+identity):
                record=self.vault.json(path.with_suffix('.meta'))
                # A chat can hold a second, independently served copy of its image.
                # Use only this asset's ownership marker; never enumerate conversations.
                owner=record.get('owner',{})
                import re
                if isinstance(owner,dict) and re.fullmatch(r'(?:chat|roleplay):[a-f0-9]{32}',str(owner.get('scope',''))) and re.fullmatch('[a-f0-9]{32}',str(owner.get('token',''))):
                    base='Qwen' if owner['scope'].startswith('chat:') else 'plugins/roleplay'
                    copy=self.vault.root/'outputs'/base/(owner['token']+'.png')
                    for candidate in (copy,copy.with_suffix('.meta')):
                        other=self.vault.scope_for(candidate)
                        if other and other!='space:'+identity:raise ValueError('Eine Chat-Kopie ist bereits separat geschützt.')
                        paths.add(candidate)
                batch=record.get('plugin_batch',{})
                if batch.get('plugin') in ('image-batch','moss-shuffle'):
                    import re
                    token=batch.get('batch'); index=batch.get('index');plugin_id=batch['plugin']
                    if isinstance(token,str) and re.fullmatch('[a-f0-9]{32}',token) and type(index) is int and index>=0 and (plugin_id=='moss-shuffle' or index<20):
                        folder=self.vault.root/'outputs/plugins'/plugin_id
                        export=folder/f'{token}_{index+1:02d}.png'
                        paths.update((export,export.with_suffix('.meta')));archives.add(folder/(token+'.zip'))
                        if plugin_id=='moss-shuffle':
                            paths.update((export.with_suffix('.png.tmp'),export.with_suffix('.meta.tmp'),path.with_suffix('.meta.tmp')))
                            archives.add(folder/(token+'.zip.tmp'))
                        plugin=self.studio.plugins.loaded.get(plugin_id)
                        if plugin:
                            with plugin['service'].lock:
                                if plugin_id=='moss-shuffle':jobs.update(plugin['service'].privacy_jobs(token))
                                else:
                                    stored=plugin['service'].batches.get(token,{})
                                    jobs.update(item.get('job_id') for item in stored.get('items',[]))
                for parameter in (record,record.get('parameters',{})):
                    if parameter.get('job_id'):jobs.add(parameter['job_id'])
                    import re
                    preview_token=parameter.get('preview_token')
                    prompt_id=parameter.get('prompt_id')
                    if isinstance(preview_token,str) and re.fullmatch('[a-f0-9]{32}',preview_token):
                        previews.add(self.vault.root/'inference/MOSS/cache/live-previews'/preview_token)
                    if isinstance(prompt_id,str) and re.fullmatch('[a-f0-9-]{32,36}',prompt_id):
                        previews.add(self.vault.root/'inference/Qwen-Image/cache/live-previews'/prompt_id)
            thumb=records.get(asset)
            if thumb and thumb.get('file'):paths.add(thumbnails.directory/thumb['file'])
            if thumb and thumb.get('cover'):
                cover=(self.vault.root/'outputs'/thumb['cover']).resolve();self.vault.relative(cover)
                existing=self.vault.scope_for(cover)
                if existing and existing!='space:'+identity:raise ValueError('Das Cover ist bereits separat geschützt.')
                paths.update((cover,cover.with_suffix('.meta')))
        for path in paths|archives:self.vault.relative(path)
        return paths,jobs,archives,previews,kind

    def protect(self, scope, config, key):
        with self.studio.jobs.lock:
            if self.studio.jobs.state['active'] or self.studio.jobs.waiting:raise ValueError('Bitte laufende Aufgaben zuerst abschließen oder stoppen.')
            name=self.target(scope)
            if self.vault.protected(scope):raise ValueError('Dieser Ordner ist bereits geschützt.')
            paths,jobs,archives,previews,kind=self.paths(scope[6:])
            if not paths:raise ValueError('Bitte zuerst Medien zum Ordner hinzufügen.')
            self.vault.create(scope,config,pending=True);self.vault.grant(scope,key)
            self.metadata(scope,{'name':name})
            for path in paths:self.vault.register_file(path,scope)
            for job in jobs:self.vault.register_job(job,scope)
            # Cached ZIPs could otherwise retain clear copies of the protected images.
            for path in archives:path.unlink(missing_ok=True)
            with self.groups.store.connect() as db:
                db.execute('INSERT OR REPLACE INTO gallery_private_groups VALUES (?,?)',(scope[6:],kind))
                db.execute('UPDATE gallery_groups SET name=? WHERE id=?',(TITLE,scope[6:]))
            self.finish(scope)
        return {'protected':True,'scope':scope}

    def finish(self, scope):
        # Rebuild the complete migration plan after an interruption, rather than trusting
        # the subset of file registrations that might have reached disk before a crash.
        name=self.target(scope)
        with self.vault.connect() as db:
            present=db.execute('SELECT 1 FROM protected_folders WHERE scope=?',(scope,)).fetchone()
        if not present:self.metadata(scope,{'name':name})
        discovered,jobs,archives,previews,kind=self.paths(scope[6:])
        for path in discovered:self.vault.register_file(path,scope)
        for job in jobs:self.vault.register_job(job,scope)
        for path in archives:path.unlink(missing_ok=True)
        import shutil
        allowed=[(self.vault.root/f'inference/{model}/cache/live-previews').resolve() for model in ('MOSS','Qwen-Image')]
        state=self.studio.jobs.state
        if any(Path(path).resolve() in discovered for result in state.get('results',{}).values() for path in result.get('images',[])):
            self.vault.register_job(state.get('id'),scope)
            if state.get('preview',{}):
                candidate=Path(state['preview']['image_path']).resolve().parent
                if any(candidate.parent==base for base in allowed):previews.add(candidate)
            state.update(prompt=TITLE,preview=None);self.studio.jobs._save()
        for folder in previews:
            resolved=folder.resolve()
            if not any(resolved.parent==base for base in allowed):raise ValueError('Ungültiger Vorschauordner.')
            if resolved.is_dir():shutil.rmtree(resolved)
        with self.groups.store.connect() as db:
            db.execute('INSERT OR REPLACE INTO gallery_private_groups VALUES (?,?)',(scope[6:],kind))
            db.execute('UPDATE gallery_groups SET name=? WHERE id=?',(TITLE,scope[6:]))
        with self.vault.connect() as db:
            paths=[self.vault.root/row[0] for row in db.execute('SELECT path FROM protected_files WHERE scope=?',(scope,))]
        for path in paths:self.vault.encrypt_file(path,scope)
        self.groups.store.compact_storage()
        self.vault.complete(scope)

    def unlock(self, scope, key):
        self.target(scope)
        with self.studio.jobs.lock:
            if self.vault.public(scope)['pending'] and (self.studio.jobs.state['active'] or self.studio.jobs.waiting):
                raise ValueError('Bitte laufende Aufgaben zuerst abschließen oder stoppen.')
            self.vault.grant(scope,key)
            if self.vault.public(scope)['pending']:self.finish(scope)
        return {'unlocked':True,'scope':scope}

    def lock(self, scope):
        self.target(scope);self.vault.revoke(scope)
        return {'locked':True,'scope':scope}

    def rename(self, identity, name):
        scope='space:'+identity;self.vault.require(scope)
        name=str(name or '').strip()
        if not 1<=len(name)<=80:raise ValueError('Bitte einen Gruppennamen mit 1 bis 80 Zeichen eingeben.')
        self.metadata(scope,{'name':name})
        with self.vault.connect() as db:db.execute('UPDATE protection_labels SET name=? WHERE scope=?',(name,scope))

    def unprotect(self, scope):
        self.target(scope);self.vault.require(scope)
        with self.studio.jobs.lock:
            if self.studio.jobs.state['active'] or self.studio.jobs.waiting:raise ValueError('Bitte laufende Aufgaben zuerst abschließen oder stoppen.')
            name=self.detail(scope[6:])['name']
            with self.vault.connect() as db:paths=[self.vault.root/row[0] for row in db.execute('SELECT path FROM protected_files WHERE scope=?',(scope,))]
            for path in paths:
                self.vault.relative(path)
                if path.is_file():self.vault.read(path)
            for path in paths:
                if path.is_file():
                    temporary=path.with_name(path.name+'.vault.tmp');temporary.write_bytes(self.vault.read(path));temporary.replace(path)
            with self.groups.store.connect() as db:
                db.execute('UPDATE gallery_groups SET name=? WHERE id=?',(name,scope[6:]))
                db.execute('DELETE FROM gallery_private_groups WHERE group_id=?',(scope[6:],))
            with self.vault.connect() as db:db.execute('DELETE FROM protected_folders WHERE scope=?',(scope,))
            self.vault.forget(scope)
        return {'protected':False,'scope':scope}

    def decorate(self, folder):
        detail=self.detail(folder['id'])
        if detail:
            folder.update(detail,privacy_scope=detail['scope'],privacy_scopes=[detail['scope']])
        else:
            folder['kind']='speech' if folder['images'] and all(asset.startswith('TTS/') for asset in folder['images']) else 'images'
            scopes=list(dict.fromkeys(scope for asset in folder['images'] if (scope:=self.vault.scope_for(self.vault.root/'outputs'/asset))))
            folder.update(private=bool(scopes),locked=any(not self.vault.allowed(scope) for scope in scopes),
                          privacy_scope=scopes[0] if scopes else 'space:'+folder['id'],privacy_scopes=scopes)
            label=self.vault.label(scopes[0]) if len(scopes)==1 else {}
            folder.update(label)
            if folder['locked']:folder['name']=label.get('public_name') or TITLE
        return folder

    def mutable(self, identity=None, asset=None):
        scope=self.vault.scope_for(self.vault.root/'outputs'/asset) if asset else 'space:'+str(identity)
        if scope and scope.startswith('space:') and self.vault.protected(scope):
            self.vault.require(scope)
            raise ValueError('Bitte den PIN-Schutz vor dem Umgruppieren entfernen.')
