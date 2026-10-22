"""Independent image edits admitted through OpenGym's shared model queue."""
import copy
import json
import re
import secrets
import shutil
import threading
import time
import uuid
import zipfile
from datetime import datetime
from pathlib import Path


PENDING = {'queued', 'running'}
SIZES = {768, 1024, 1280, 1536}


class Service:
    def __init__(self, context):
        self.context = context
        from app.privacy import get_vault
        self.vault = get_vault(context.root)
        self.lock = threading.RLock()
        self.path = context.data / 'batches.json'
        self.inputs = context.data / 'inputs'
        self.inputs.mkdir(exist_ok=True)
        try:
            self.batches = json.loads(self.path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            self.batches = {}
        interrupted = False
        for batch in self.batches.values():
            for item in batch['items']:
                if item['status'] in PENDING:
                    item['status'] = 'interrupted'
                    interrupted = True
        if interrupted:
            self.save()

    def save(self):
        temporary = self.path.with_suffix('.tmp')
        temporary.write_text(json.dumps(self.batches, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        # Windows scanners may briefly hold the destination after an atomic write.
        for attempt in range(6):
            try:
                temporary.replace(self.path)
                break
            except PermissionError:
                if attempt==5:raise
                time.sleep(.025*(attempt+1))

    def batch(self, identity):
        if not isinstance(identity, str) or not re.fullmatch('[a-f0-9]{32}', identity) or identity not in self.batches:
            raise ValueError('Batch nicht verfügbar.')
        return self.batches[identity]

    def change(self, identity, index, **changes):
        with self.lock:
            self.batch(identity)['items'][index].update(changes)
            self.save()

    def history(self):
        with self.lock:
            rows = copy.deepcopy(sorted(self.batches.values(), key=lambda b: b['created_at'], reverse=True))
        for batch in rows:
            batch['active'] = any(item['status'] in PENDING for item in batch['items'])
            scopes=list(dict.fromkeys(scope for item in batch['items'] if item.get('asset') and (scope:=self.vault.scope_for(self.context.root/'outputs'/item['asset']))))
            batch['private_scopes']=scopes
            batch['locked']=any(not self.vault.allowed(scope) for scope in scopes)
            if batch['locked']:
                batch.update(prompt='Geschützter Batch',items=[])
                continue
            for item in batch['items']:
                item.pop('input', None)
        return {'items': rows}

    @staticmethod
    def resolve_source(token):
        # Same allowlist and protected-image checks as the ordinary Image Edit app.
        from app.api import source_path
        return Path(source_path(token))

    def generate(self, data):
        images = data.get('images')
        prompt = data.get('prompt')
        if not isinstance(images, list) or not 1 <= len(images) <= 20:
            raise ValueError('Bitte 1 bis 20 Bilder auswählen.')
        if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 4000:
            raise ValueError('Bitte einen Prompt mit höchstens 4.000 Zeichen eingeben.')
        try:
            size, steps, seed = int(data.get('size', 1024)), int(data.get('steps', 25)), int(data.get('seed', 42))
        except (TypeError, ValueError):
            raise ValueError('Ungültige Bildparameter.') from None
        if size not in SIZES or not 10 <= steps <= 50 or not 0 <= seed < 2**32:
            raise ValueError('Ungültige Bildparameter.')
        identity = data.get('model')
        if not isinstance(identity, str) or not identity:
            raise ValueError('Bitte ein installiertes Bearbeitungsmodell auswählen.')
        spec = self.context.models.spec('image_edit', identity)
        engine = self.context.models.engine('image_edit', identity)
        if not engine.installed():
            raise ValueError('Bitte zuerst das Bearbeitungsmodell installieren.')
        sources = []
        for image in images:
            if not isinstance(image, dict) or not isinstance(image.get('source'), str):
                raise ValueError('Ungültige Bildauswahl.')
            source = self.resolve_source(image['source'])
            sources.append((source, str(image.get('name') or source.name)[:160]))
        batch_id = uuid.uuid4().hex
        batch = {'id': batch_id, 'created_at': time.time(), 'prompt': prompt.strip(),
                 'model': spec['id'], 'model_label': spec['label'], 'size': size, 'steps': steps, 'items': []}
        prepared = []
        try:
            for index, (source, name) in enumerate(sources):
                target = self.inputs / f'{batch_id}_{index}.png'
                prepared.append(target)
                shutil.copyfile(source, target)
                batch['items'].append({'name': name, 'input': target.name, 'status': 'queued',
                                       'seed': secrets.randbelow(2**32) if data.get('randomize', True) else seed})
            # Hold the admission lock across the whole batch: never partially fill a full queue.
            with self.context.jobs.lock:
                jobs = self.context.jobs
                available = 20 - len(jobs.waiting) + int(not jobs.state['active'])
                if jobs.state['active'] and jobs.state['phase'] == 'failed':
                    raise ValueError('Bitte OpenGym nach dem Worker-Fehler neu starten.')
                if len(images) > available:
                    raise ValueError(f'Nur noch {available} Plätze in der Warteschlange frei. Bitte weniger Bilder wählen.')
                with self.lock:
                    self.batches[batch_id] = batch
                    self.save()
                for index, item in enumerate(batch['items']):
                    def work(job, index=index):
                        self.work(batch_id, index, engine, job)
                    def cancelled(index=index):
                        self.change(batch_id, index, status='cancelled')
                    state = jobs.submit(f"Image Batch · {index+1}/{len(images)}", batch['prompt'], item['seed'],
                                        work, engine.unload, on_cancel=cancelled)
                    self.change(batch_id, index, job_id=state.get('submission', state)['id'])
            return {'id': batch_id, 'queued': len(images)}
        except Exception:
            # Only unadmitted private input copies are discarded; source files stay intact.
            if batch_id not in self.batches:
                for path in prepared:
                    path.unlink(missing_ok=True)
            raise

    def work(self, identity, index, engine, job):
        with self.lock:
            batch = copy.deepcopy(self.batch(identity))
        item = batch['items'][index]
        try:
            job.check()
            self.change(identity, index, status='running')
            self.context.prepare(engine)
            job.report(0, desc=f"Bild {index+1}/{len(batch['items'])} · {item['name']}")
            path, files, parameters = engine.edit([str(self.inputs / item['input'])], batch['prompt'],
                batch['size'], batch['steps'], item['seed'], job.report, preview=job.preview)
            source = Path(path).resolve()
            outputs = (self.context.root / 'outputs').resolve()
            if not source.is_relative_to(outputs) or source.suffix != '.png' or not source.is_file():
                raise ValueError('Ungültige Bildausgabe.')
            # Keep the standard model original in Spaces, as with other image plugins.
            asset = source.relative_to(outputs).as_posix()
            self.change(identity, index, asset=asset)
            metadata = json.loads(source.with_suffix('.meta').read_text(encoding='utf-8'))
            metadata['plugin_batch'] = {'plugin': self.context.id, 'batch': identity, 'index': index}
            temporary_meta = source.with_suffix('.meta.tmp')
            temporary_meta.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding='utf-8')
            temporary_meta.replace(source.with_suffix('.meta'))
            from app.gallery_groups import GalleryGroups
            groups = GalleryGroups(self.context.root / 'data/opengym.sqlite3')
            group_id = groups.assign_batch(self.context.id, identity,
                'Image Batch · ' + datetime.fromtimestamp(batch['created_at']).strftime('%d.%m. %H:%M'), asset)
            with self.lock:
                self.batch(identity)['group_id'] = group_id
                self.save()
            target = self.context.outputs / f'{identity}_{index+1:02d}.png'
            temporary = target.with_suffix('.png.tmp')
            shutil.copyfile(source, temporary)
            target.with_suffix('.meta').write_text(json.dumps(dict(metadata, source=asset), ensure_ascii=False, indent=2), encoding='utf-8')
            temporary.replace(target)
            self.change(identity, index, output=target.name)
            job.publish('Image Batch', [str(target)], [str(target), str(target.with_suffix('.meta'))],
                        f"Bild {index+1}/{len(batch['items'])} gespeichert.", item['seed'])
            self.change(identity, index, status='completed', url=f'/api/media/plugins/{self.context.id}/{target.name}')
        except Exception as error:
            self.change(identity, index, status='cancelled' if job.cancelled.is_set() else 'failed', error=str(error)[:250])
            raise

    def cancel(self, data):
        with self.lock:
            batch = copy.deepcopy(self.batch(data.get('id')))
        index = data.get('item')
        if index is not None and (type(index) is not int or not 0 <= index < len(batch['items'])):
            raise ValueError('Bild nicht verfügbar.')
        items = batch['items'] if index is None else [batch['items'][index]]
        # Remove queued work first so cancelling the running item cannot start another owned item.
        for item in sorted(items, key=lambda row: row['status'] == 'running'):
            if item['status'] in PENDING and item.get('job_id'):
                self.context.jobs.cancel(item['job_id'])
        return self.history()

    def delete(self, identity):
        with self.context.jobs.lock, self.lock:
            batch = self.batch(identity)
            if any(item['status'] in PENDING for item in batch['items']):
                raise ValueError('Bitte zuerst alle Aufträge dieses Batches stoppen.')
            outputs = (self.context.root / 'outputs').resolve()
            paths, assets = [], []
            for item in batch['items']:
                if item.get('asset'):
                    original = (outputs / item['asset']).resolve()
                    if not original.is_relative_to(outputs) or original.suffix != '.png':
                        raise ValueError('Ungültige Bildausgabe.')
                    if original.is_file():
                        self.vault.require(self.vault.scope_for(original)) if self.vault.scope_for(original) else None
                        meta = self.vault.json(original.with_suffix('.meta'))
                        if meta.get('plugin_batch', {}) != {'plugin': self.context.id, 'batch': identity, 'index': batch['items'].index(item)}:
                            raise ValueError('Die Bildzuordnung wurde geändert; das Original bleibt erhalten.')
                        paths.append(original)
                    assets.append(item['asset'])
                for name in (item.get('output'), item['input']):
                    if not name:
                        continue
                    folder = self.inputs if name == item['input'] else self.context.outputs
                    path = (folder / name).resolve()
                    if path.parent != folder.resolve():
                        raise ValueError('Ungültiger Exportpfad.')
                    paths.append(path)
                    if folder == self.context.outputs:
                        assets.append(f'plugins/{self.context.id}/{name}')
            # Validate every ownership marker before removing any batch file.
            for path in paths:
                path.unlink(missing_ok=True)
                path.with_suffix('.meta').unlink(missing_ok=True)
            from app.gallery_groups import GalleryGroups
            from app.thumbnails import ThumbnailStore
            groups = GalleryGroups(self.context.root / 'data/opengym.sqlite3')
            thumbnails = ThumbnailStore(self.context.root / 'data/opengym.sqlite3', outputs)
            for asset in assets:
                groups.remove(asset)
                thumbnails.remove(asset)
            (self.context.outputs / (identity + '.zip')).unlink(missing_ok=True)
            del self.batches[identity]
            self.save()
        return {'deleted': True}

    def download(self, identity):
        with self.lock:
            batch = copy.deepcopy(self.batch(identity))
            paths=[self.context.outputs/item['output'] for item in batch['items'] if item.get('output')]
            if any(self.vault.scope_for(path) for path in paths):
                import io
                from fastapi.responses import Response
                # Explicit export only: decrypt in RAM and never cache a clear ZIP on disk.
                buffer=io.BytesIO()
                with zipfile.ZipFile(buffer,'w',zipfile.ZIP_DEFLATED) as bundle:
                    for index,item in enumerate(batch['items'],1):
                        if not item.get('output'):continue
                        path=self.context.outputs/item['output']
                        if path.is_file():
                            bundle.writestr(f'{index:02d}.png',self.vault.read(path))
                            bundle.writestr(f'{index:02d}.meta',self.vault.read(path.with_suffix('.meta')))
                    bundle.writestr('batch.json',json.dumps(batch,ensure_ascii=False,indent=2))
                return Response(buffer.getvalue(),media_type='application/zip',headers={
                    'Content-Disposition':f'attachment; filename="{identity}.zip"','Cache-Control':'no-store'})
            target = self.context.outputs / (identity + '.zip')
            with zipfile.ZipFile(target.with_suffix('.zip.tmp'), 'w', zipfile.ZIP_DEFLATED) as bundle:
                for index, item in enumerate(batch['items'], 1):
                    if not item.get('output'):
                        continue
                    path = self.context.outputs / item['output']
                    if path.is_file():
                        bundle.write(path, f'{index:02d}.png')
                        bundle.write(path.with_suffix('.meta'), f'{index:02d}.meta')
                bundle.writestr('batch.json', json.dumps(batch, ensure_ascii=False, indent=2))
            target.with_suffix('.zip.tmp').replace(target)
            return target

    def call(self, action, data):
        if action == 'history': return self.history()
        if action == 'generate': return self.generate(data)
        if action == 'cancel': return self.cancel(data)
        if action == 'delete': return self.delete(data.get('id'))
        raise ValueError('Unbekannte Plugin-Aktion.')


def create(context):
    return Service(context)
