"""Opt-in asset previews and queued local image covers; voice portraits are inherited."""
import hashlib
import json
import re
import secrets
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import quote

from app.chat_store import ChatStore
from app.paths import PROJECT, OUTPUTS


def voice_identity(record):
    if record.get('contact_id'):
        return record['contact_id']
    if record.get('profile_id'):
        return record['profile_id']
    if record.get('mode') == 'clone':
        identity = Path(record.get('reference') or '').stem
        return identity if re.fullmatch(r'[a-f0-9]{32}', identity) else None
    speaker = record.get('speaker')
    return 'preset-' + speaker if speaker else None


class ThumbnailStore:
    def __init__(self, database=None, outputs=None):
        self.store = ChatStore(database or PROJECT / 'data/opengym.sqlite3')
        self.outputs = Path(outputs or OUTPUTS)
        self.directory = self.outputs / 'thumbnails'
        with self.store.connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS asset_thumbnails (
                asset TEXT PRIMARY KEY, file TEXT, cover TEXT, status TEXT NOT NULL,
                job_id TEXT, model TEXT, error TEXT, updated_at REAL NOT NULL)''')

    def asset_path(self, identity):
        from app.gallery_groups import GalleryGroups
        if not isinstance(identity, str):
            raise ValueError('Asset nicht verfügbar.')
        path = GalleryGroups.validate_image(identity)
        if not path.is_relative_to(self.outputs.resolve()):
            raise ValueError('Asset nicht verfügbar.')
        return path

    def records(self):
        with self.store.connect() as db:
            db.row_factory = sqlite3.Row
            return {row['asset']: dict(row) for row in db.execute('SELECT * FROM asset_thumbnails')}

    def update(self, identity, **values):
        allowed = {'file', 'cover', 'status', 'job_id', 'model', 'error'}
        if set(values) - allowed:
            raise ValueError('Ungültiger Thumbnail-Status.')
        with self.store.connect() as db:
            db.execute("INSERT OR IGNORE INTO asset_thumbnails(asset,status,updated_at) VALUES(?,'queued',?)", (identity, time.time()))
            db.execute('UPDATE asset_thumbnails SET ' + ','.join(key+'=?' for key in values) + ',updated_at=? WHERE asset=?',
                       (*values.values(), time.time(), identity))

    def public(self,record):
        from app.privacy import get_vault
        scope=get_vault(self.outputs.parent).scope_for(self.directory/record['file']) if record['file'] else None
        return {'status': record['status'], 'job_id': record['job_id'], 'model': record['model'],
                'error': record['error'], 'origin': 'custom',
                'url': '/api/thumbnails/'+record['file']+('?private='+quote(scope) if scope else '') if record['file'] else None}

    def save(self, identity, image_path, *, cover=None, model=None):
        import io
        from PIL import Image, ImageOps
        from app.privacy import get_vault
        vault=get_vault(self.outputs.parent);scope=vault.scope_for(image_path)
        self.asset_path(identity)
        if not self.directory.resolve().is_relative_to(self.outputs.resolve()):
            raise ValueError('Thumbnail-Verzeichnis nicht verfügbar.')
        self.directory.mkdir(parents=True, exist_ok=True)
        name = hashlib.sha256(identity.encode()).hexdigest()+'-'+uuid.uuid4().hex[:12]+'.webp'
        destination = self.directory / name
        temporary = destination.with_suffix('.tmp')
        previous = self.records().get(identity, {}).get('file')
        try:
            with Image.open(io.BytesIO(vault.read(image_path,background=True)) if scope else image_path) as original:
                image = ImageOps.exif_transpose(original)
                image = image.convert('RGBA' if 'A' in image.getbands() else 'RGB')
                image.thumbnail((512, 512), Image.Resampling.LANCZOS)
                if scope:
                    buffer=io.BytesIO();image.save(buffer,format='WEBP',quality=86,method=4)
                    vault.register_file(destination,scope)
                    temporary.write_bytes(vault.seal(scope,buffer.getvalue(),'image/webp'))
                else:image.save(temporary, format='WEBP', quality=86, method=4)
            self.asset_path(identity)  # The asset may have been deleted during inference.
            temporary.replace(destination)
            self.update(identity, file=name, cover=cover, status='ready', error=None, model=model)
        except BaseException:
            destination.unlink(missing_ok=True)
            raise
        finally:
            temporary.unlink(missing_ok=True)
        if previous and re.fullmatch(r'[a-f0-9]{64}-[a-f0-9]{12}\.webp', previous):
            (self.directory / previous).unlink(missing_ok=True)
        return self.public(self.records()[identity])

    def file(self, token):
        if not re.fullmatch(r'[a-f0-9]{64}-[a-f0-9]{12}\.webp', token):
            raise ValueError('Thumbnail nicht verfügbar.')
        record = next((row for row in self.records().values() if row['file'] == token), None)
        if not record:
            raise ValueError('Thumbnail nicht verfügbar.')
        self.asset_path(record['asset'])
        if not self.directory.resolve().is_relative_to(self.outputs.resolve()):
            raise ValueError('Thumbnail nicht verfügbar.')
        path = self.directory / token
        if not path.is_file() or path.resolve().parent != self.directory.resolve():
            raise ValueError('Thumbnail nicht verfügbar.')
        return path, Path(record['asset']).stem+'-thumbnail.webp'

    def remove(self, identity):
        record = self.records().get(identity)
        if record and record['file'] and self.directory.resolve().is_relative_to(self.outputs.resolve()) and re.fullmatch(r'[a-f0-9]{64}-[a-f0-9]{12}\.webp', record['file']):
            (self.directory / record['file']).unlink(missing_ok=True)
        with self.store.connect() as db:
            db.execute('DELETE FROM asset_thumbnails WHERE asset=?', (identity,))


class ThumbnailService:
    def __init__(self, studio, store=None):
        self.studio, self.store = studio, store or ThumbnailStore()
        self.lock = threading.RLock()
        with self.store.store.connect() as db:
            db.execute("UPDATE asset_thumbnails SET status='interrupted',error='Thumbnail-Erstellung unterbrochen.' WHERE status IN ('queued','running')")

    def decorate(self, items, *, contacts=None):
        records = self.store.records()
        for item in items:
            record = records.get(item['id'])
            item['thumbnail'] = self.store.public(record) if record else None
            contact = (contacts or {}).get(item.get('voice_contact'))
            if contact:
                item['speaker_name'] = contact['name']
                portrait = contact.get('portrait') or {}
                avatar = None
                if portrait.get('model') == 'Qwen-Image':
                    name = portrait.get('file')
                    if isinstance(name, str) and Path(name).name == name and '\\' not in name and Path(name).suffix == '.png':
                        path = self.store.outputs / 'Qwen-Image' / name
                        if path.is_file():
                            avatar = '/api/media/Qwen-Image/'+quote(name)+'?v='+str(path.stat().st_mtime_ns)
                elif portrait.get('local'):
                    path = self.store.outputs.parent / 'inference/TTS/voices/avatars' / (contact['id']+'.png')
                    if path.is_file():
                        avatar = '/api/voice/contacts/'+quote(contact['id'])+'/avatar?v='+str(path.stat().st_mtime_ns)
                if avatar:
                    item['speaker_avatar'] = avatar
                    if not item['thumbnail'] or not item['thumbnail']['url']:
                        inherited = dict(item['thumbnail'] or {})
                        inherited.update(url=avatar, origin='speaker', status=inherited.get('status', 'ready'))
                        item['thumbnail'] = inherited
        return items

    def create(self, identity, model=None):
        with self.studio.jobs.lock, self.lock:
            source = self.store.asset_path(identity)
            if source.suffix == '.png':
                return {'thumbnail': self.store.save(identity, source), 'queued': False}
            state = self.studio.jobs.snapshot()
            live = {job['id'] for job in ([state] if state['active'] else []) + state.get('queue', [])}
            existing = self.store.records().get(identity)
            if existing and existing['status'] in ('queued', 'running') and existing['job_id'] in live:
                return {'queued': True, 'job': state, 'thumbnail': self.store.public(existing)}
            spec = self.studio.models.spec('text_to_image', model)
            engine = self.studio.models.engine('text_to_image', spec['id'])
            if not engine.installed():
                raise ValueError('Bitte zuerst ein lokales Bildmodell installieren.')
            from app.privacy import get_vault
            from app.privacy.vault import viewer
            vault=get_vault(self.store.outputs.parent);private_scope=vault.scope_for(source)
            session=viewer.get()
            metadata = vault.json(source.with_suffix('.meta'))
            if private_scope and not hasattr(engine,'generate_owned'):
                raise ValueError('Dieses Bildmodell unterstützt noch keine verschlüsselte Ausgabe.')
            parameters = metadata.get('parameters') or {}
            description = str(metadata.get('text') or parameters.get('prompt') or metadata.get('prompt') or source.stem)[:1000]
            prompt = ('Create a striking square album cover illustration inspired by this audio: '+description+
                      '. A single clear visual subject, atmospheric composition, rich detail, elegant lighting. '
                      'Fill the frame. No text, no typography, no lettering, no watermark.')
            seed = secrets.randbelow(2**32)
            request = dict(prompt=prompt, negative_prompt='text, letters, watermark, low quality',
                           width=512, height=512, steps=30, cfg=3.0, seed=seed, num_images=1, offload='sequential')
            engine.validate(request)
            self.store.update(identity, status='queued', error=None, model=spec['id'], job_id=None)

            def work(context):
                session_token=viewer.set(session)
                try:
                    with self.lock:
                        self.store.update(identity, status='running', job_id=context.job_id)
                    self.store.asset_path(identity)
                    context.report(0, desc='Thumbnail-Modell wird geladen …')
                    self.studio.prepare_engine(engine)
                    def progress(value=0, desc='Working…', **_):
                        context.report(value, desc='Thumbnail · '+desc)
                    if private_scope:
                        from app.chat_assets import ChatAssets
                        images,metadata_path,message=engine.generate_owned(request,progress,preview=context.preview,
                            owner=ChatAssets.owner(private_scope,uuid.uuid4().hex))
                    else:images, metadata_path, message = engine.generate(request, progress, preview=context.preview)
                    context.check()
                    image = Path(images[0]).resolve()
                    if not image.is_relative_to(self.store.outputs.resolve()):
                        raise ValueError('Thumbnail-Bild nicht verfügbar.')
                    self.store.save(identity, image, cover=image.relative_to(self.store.outputs).as_posix(), model=spec['id'])
                    context.publish('Thumbnail · '+spec['label'], [str(image)], [str(image), str(metadata_path)], 'Thumbnail gespeichert.', seed)
                except BaseException as error:
                    from app.jobs import JobCancelled
                    self.store.update(identity, status='cancelled' if isinstance(error, JobCancelled) else 'failed', error=str(error))
                    raise
                finally:viewer.reset(session_token)

            def cancel():
                with self.lock:
                    self.store.update(identity, status='cancelled', error=None)
            try:
                job = self.studio.jobs.submit('Thumbnail · '+spec['label'], 'Geschützter Ordner' if private_scope else description, seed, work, engine.unload,
                                              kind='image', on_cancel=cancel)
                job_id = job.get('submission', {}).get('id') or job['id']
                if private_scope:vault.register_job(job_id,private_scope)
                self.store.update(identity, job_id=job_id)
                return {'queued': True, 'job': job, 'thumbnail': self.store.public(self.store.records()[identity])}
            except BaseException as error:
                self.store.update(identity, status='failed', error=str(error))
                raise
