"""Public lock-screen labels, explicit covers and scoped deletion without decryption."""
import io
import shutil
import re
import threading
import uuid
from pathlib import Path

from app.chat_assets import cancel_chat_jobs, wait_for_chat_jobs
from app.privacy.crypto import scope_id


class ProtectionManagement:
    def __init__(self, privacy):
        self.privacy=privacy;self.vault=privacy.vault;self.studio=privacy.studio
        self.lock=threading.RLock()
        self.covers=self.vault.root/'outputs/privacy-covers'

    @staticmethod
    def options(value):
        if not isinstance(value,dict):raise ValueError('Bitte einen öffentlichen Namen für den PIN-Schutz angeben.')
        if not isinstance(value.get('name'),str):raise ValueError('Bitte einen öffentlichen Namen angeben.')
        name=value['name'].strip()
        if not 1<=len(name)<=80:raise ValueError('Bitte einen Namen mit 1 bis 80 Zeichen angeben.')
        prompt=str(value.get('prompt','')).strip()
        if len(prompt)>1000:raise ValueError('Die Cover-Beschreibung darf höchstens 1.000 Zeichen enthalten.')
        return {'name':name,'prompt':prompt,'generate_cover':value.get('generate_cover') is True,'model':value.get('model')}

    def save(self, scope, value):
        self.vault.require(scope);value=self.options(value)
        with self.vault.connect() as db:
            db.execute('INSERT INTO protection_labels(scope,name) VALUES (?,?) ON CONFLICT(scope) DO UPDATE SET name=excluded.name',(scope,value['name']))
        if value['generate_cover']:
            try:self.cover(scope,value)
            except (ValueError,RuntimeError) as error:
                with self.vault.connect() as db:db.execute("UPDATE protection_labels SET cover_status='failed',cover_error=? WHERE scope=?",(str(error),scope))
        return self.vault.label(scope)

    def reset(self,scope):
        with self.vault.connect() as db:db.execute('DELETE FROM protection_attempts WHERE scope=?',(scope,))

    def failure(self,scope):
        scope_id(scope)
        with self.lock:
            if not self.vault.protected(scope):return {'deleted':True,'remaining':0}
            with self.vault.connect() as db:
                db.execute('INSERT INTO protection_attempts VALUES (?,1) ON CONFLICT(scope) DO UPDATE SET count=count+1',(scope,))
                count=db.execute('SELECT count FROM protection_attempts WHERE scope=?',(scope,)).fetchone()[0]
            if count>=3:
                with self.vault.lock:
                    for pair in list(self.vault.grants):
                        if pair[1]==scope:self.vault.grants.pop(pair,None)
                self.delete(scope)
                return {'deleted':True,'remaining':0}
            return {'deleted':False,'remaining':3-count}

    def cover(self,scope,value):
        from PIL import Image,ImageOps
        self.vault.require(scope)
        spec=self.studio.models.spec('text_to_image',value.get('model'))
        engine=self.studio.models.engine('text_to_image',spec['id'])
        if not engine.installed():raise ValueError('Bitte zuerst ein lokales Bildmodell installieren.')
        with self.vault.connect() as db:
            current=db.execute('SELECT cover_job FROM protection_labels WHERE scope=?',(scope,)).fetchone()
        state=self.studio.jobs.snapshot();active={row['id'] for row in ([state] if state['active'] else [])+state.get('queue',[])}
        if current and current[0] in active:raise ValueError('Für diesen Ordner wird bereits ein Cover erzeugt.')
        prompt=value['prompt'] or value['name']
        request=dict(prompt='Create a distinctive square cover illustration: '+prompt+'. No text or lettering.',negative_prompt='text, watermark',width=512,height=512,steps=30,cfg=3.0,seed=int(uuid.uuid4().hex[:8],16),num_images=1,offload='sequential')
        engine.validate(request)
        def status(value,error=None):
            with self.vault.connect() as db:db.execute('UPDATE protection_labels SET cover_status=?,cover_error=? WHERE scope=?',(value,error,scope))
        def work(job):
            generated=[]
            try:
                status('running');job.report(0,desc='Cover-Modell wird geladen …');self.studio.prepare_engine(engine)
                images,metadata,_=engine.generate(request,job.report,preview=job.preview)
                generated=[Path(images[0]).resolve(),Path(metadata).resolve()]
                outputs=(self.vault.root/'outputs').resolve()
                if any(not path.is_relative_to(outputs) for path in generated):raise ValueError('Ungültige Cover-Ausgabe.')
                job.check()
                with Image.open(generated[0]) as image:
                    image=ImageOps.exif_transpose(image).convert('RGB');image.thumbnail((512,512))
                    buffer=io.BytesIO();image.save(buffer,format='WEBP',quality=88)
                self.covers.mkdir(parents=True,exist_ok=True)
                name=scope.split(':')[1]+'-'+uuid.uuid4().hex[:12]+'.webp'
                destination=self.covers/name
                with self.studio.jobs.lock:
                    job.check()
                    if not self.vault.protected(scope):return
                    destination.write_bytes(buffer.getvalue())
                    with self.vault.connect() as db:
                        previous=db.execute('SELECT cover FROM protection_labels WHERE scope=?',(scope,)).fetchone()
                        db.execute("UPDATE protection_labels SET cover=?,cover_status='ready',cover_error=NULL WHERE scope=?",(name,scope))
                    if previous and previous[0]:self.cover_file(previous[0],referenced=False).unlink(missing_ok=True)
                    job.publish('Cover',[str(destination)],[str(destination)],'Cover gespeichert.',request['seed'])
            except BaseException as error:
                from app.jobs import JobCancelled
                status('cancelled' if isinstance(error,JobCancelled) else 'failed',str(error));raise
            finally:
                # These are this task's temporary cover originals, not user source media.
                outputs=(self.vault.root/'outputs').resolve()
                for path in generated:
                    if path.is_relative_to(outputs) and path.parent.name in ('MOSS','Qwen-Image'):path.unlink(missing_ok=True)
        with self.studio.jobs.lock:
            status('queued')
            result=self.studio.jobs.submit('Cover',value['name'],request['seed'],work,engine.unload,on_cancel=lambda:status('cancelled'))
            identity=result.get('submission',result)['id'];self.vault.register_job(identity,scope)
            with self.vault.connect() as db:db.execute('UPDATE protection_labels SET cover_job=? WHERE scope=?',(identity,scope))

    def cover_file(self,name,referenced=True):
        if not isinstance(name,str) or not re.fullmatch('[a-f0-9]{32}-[a-f0-9]{12}\\.webp',name):raise ValueError('Cover nicht verfügbar.')
        path=(self.covers/name).resolve()
        if path.parent!=self.covers.resolve() or not path.is_relative_to((self.vault.root/'outputs').resolve()):raise ValueError('Cover nicht verfügbar.')
        if referenced:
            with self.vault.connect() as db:row=db.execute('SELECT 1 FROM protection_labels WHERE cover=?',(name,)).fetchone()
            if not row or not path.is_file():raise ValueError('Cover nicht verfügbar.')
        return path

    def delete(self,scope):
        """Delete only this scope's registered ciphertext; no key or transcript read."""
        scope_id(scope);prefix,identity=scope.split(':')
        with self.lock:
            if prefix=='space':
                self.privacy.folders.target(scope);service=None
                with self.privacy.folders.groups.store.connect() as db:
                    members={row[0] for row in db.execute('SELECT image FROM gallery_members WHERE group_id=?',(identity,))}
                if not self.vault.protected(scope) and not any(self.vault.scope_for(self.vault.root/'outputs'/asset) for asset in members):raise ValueError('Dieser Ordner ist nicht PIN-geschützt.')
            else:
                _,_,service,chats=self.privacy.target(scope)
                if not self.vault.protected(scope):raise ValueError('Dieser Chat ist nicht PIN-geschützt.')
                members=set()
            with self.studio.jobs.lock:
                if service:
                    with service.lock:service.deleting.add(identity)
                with self.vault.lock:
                    for pair in list(self.vault.grants):
                        if pair[1]==scope:self.vault.grants.pop(pair,None)
                with self.vault.connect() as db:jobs={row[0] for row in db.execute('SELECT id FROM protected_jobs WHERE scope=?',(scope,))}
                worker=cancel_chat_jobs(self.studio.jobs,jobs)
            try:
                wait_for_chat_jobs(worker)
                with self.studio.jobs.lock:
                    groups=self.privacy.folders.groups;outputs=self.vault.root/'outputs'
                    with self.vault.connect() as db:paths={self.vault.root/row[0] for row in db.execute('SELECT path FROM protected_files WHERE scope=?',(scope,))}
                    for path in paths:
                        if (path.suffix=='.png' and path.parent.name in ('MOSS','Qwen-Image')) or (path.suffix=='.wav' and path.parent.name=='TTS'):members.add(path.relative_to(outputs).as_posix())
                    with groups.store.connect() as db:
                        members.update(row[0] for row in db.execute('SELECT image FROM gallery_chat_assets WHERE scope=?',(scope,)))
                    from app.thumbnails import ThumbnailStore
                    thumbnails=ThumbnailStore(self.vault.root/'data/opengym.sqlite3',outputs)
                    records=thumbnails.records()
                    for asset in members:
                        path=outputs/asset
                        paths.update((path,path.with_suffix('.meta')))
                        record=records.get(asset) or {}
                        if record.get('file'):paths.add(thumbnails.directory/record['file'])
                        if record.get('cover'):
                            cover=outputs/record['cover']
                            if self.vault.scope_for(cover) in (None,scope):paths.update((cover,cover.with_suffix('.meta')))
                        # An inherited chat folder may be deleted without decrypting its metadata.
                        token=re.search(r'_([a-f0-9]{32})_[a-f0-9]{12}\.(?:png|wav)$',path.name)
                        owner=self.vault.scope_for(path)
                        if token and owner:
                            copy=outputs/('Qwen' if owner.startswith('chat:') else 'plugins/roleplay')/(token[1]+path.suffix)
                            if self.vault.scope_for(copy)==owner:paths.update((copy,copy.with_suffix('.meta')))
                    label=self.vault.label(scope)
                    if label.get('cover_file'):paths.add(self.cover_file(label['cover_file'],referenced=False))
                    with self.vault.connect() as db:caches=[self.vault.cache_path(self.vault.root/row[0]) for row in db.execute('SELECT path FROM protected_caches WHERE scope=?',(scope,))]
                    # Preflight every absolute path before deleting any file or cache.
                    for path in paths:self.vault.relative(path)
                    for folder in caches:self.vault.cache_path(folder)
                    removed={str(path.resolve()) for path in paths}
                    for path in paths:path.unlink(missing_ok=True)
                    for folder in caches:
                        if folder.is_dir():shutil.rmtree(folder)
                    for asset in members:thumbnails.remove(asset)
                    with groups.store.connect() as db:
                        for asset in members:
                            db.execute('DELETE FROM gallery_members WHERE image=?',(asset,));db.execute('DELETE FROM gallery_order WHERE item=?',(asset,));db.execute('DELETE FROM gallery_chat_assets WHERE image=?',(asset,))
                        if prefix=='space':
                            db.execute('DELETE FROM gallery_private_groups WHERE group_id=?',(identity,));db.execute('DELETE FROM gallery_groups WHERE id=?',(identity,))
                        else:
                            db.execute('DELETE FROM gallery_groups WHERE id IN (SELECT group_id FROM gallery_chat_groups WHERE scope=?)',(scope,))
                        db.execute('DELETE FROM gallery_groups WHERE id NOT IN (SELECT group_id FROM gallery_members) AND id NOT IN (SELECT group_id FROM gallery_private_groups)')
                    with self.vault.connect() as db:
                        for path in paths:db.execute('DELETE FROM protected_files WHERE path=?',(self.vault.relative(path),))
                        db.execute('DELETE FROM protected_folders WHERE scope=?',(scope,))
                    if service:
                        with service.lock:
                            if prefix=='chat':service._delete_stopped(identity)
                            else:
                                service.store.delete(identity);service.chats.pop(identity,None);service.memories.pop(identity,None);service.leases.pop(identity,None)
                    self.vault.forget(scope)
                    for result in self.studio.jobs.state.get('results',{}).values():
                        for key in ('images','files'):result[key]=[path for path in result.get(key,[]) if str(Path(path).resolve()) not in removed]
                    if self.studio.jobs.state.get('id') in jobs:self.studio.jobs.state.update(prompt='[Gelöscht]',preview=None,items=[])
                    self.studio.jobs._save()
                    return {'deleted':True,'scope':scope}
            finally:
                if service:
                    with service.lock:service.deleting.discard(identity)
