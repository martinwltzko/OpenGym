"""Delete only media owned by one conversation, including its export copies."""
import json
import re
import shutil
import threading
from pathlib import Path

from app.gallery_groups import GalleryGroups
from app.thumbnails import ThumbnailStore


def cancel_chat_jobs(jobs, identities):
    """Call under the admission lock; join the returned worker outside all locks."""
    identities={identity for identity in identities if identity}
    worker=jobs.thread if jobs.state['active'] and jobs.state['id'] in identities else None
    for identity in identities:jobs.cancel(identity)
    return worker


def wait_for_chat_jobs(worker):
    if worker and worker is not threading.current_thread():
        worker.join(30)
        if worker.is_alive():raise ValueError('Der Auftrag wird noch gestoppt. Bitte das Löschen erneut versuchen.')


def chat_media_requests(chat):
    return [request for message in chat['messages'] for request in message.get('requests',[])]+list(chat.get('setup_assets',[]))


class ChatAssets:
    def __init__(self, root, exports, scope):
        self.root=Path(root).resolve();self.outputs=self.root/'outputs';self.exports=Path(exports).resolve()
        if not re.fullmatch(r'(?:chat|roleplay):[0-9a-f]{32}',scope):raise ValueError('Ungültiges Gespräch.')
        if not self.outputs.resolve().is_relative_to(self.root) or not self.exports.is_relative_to(self.outputs.resolve()):raise ValueError('Ungültiger Chat-Ausgabeordner.')
        self.scope=scope;self.groups=GalleryGroups(self.root/'data/opengym.sqlite3')
        self.thumbnails=ThumbnailStore(self.root/'data/opengym.sqlite3',self.outputs)

    @staticmethod
    def owner(scope, token):
        if not re.fullmatch(r'(?:chat|roleplay|space):[0-9a-f]{32}',scope) or not re.fullmatch('[0-9a-f]{32}',token):
            raise ValueError('Ungültiger Bildbesitzer.')
        return {'scope':scope,'token':token}

    def confined(self, path, folder):
        path=Path(path);folder=Path(folder).resolve()
        if not folder.is_relative_to(self.outputs.resolve()) or path.resolve().parent!=folder:
            raise ValueError('Verknüpfte Bildpfade können nicht gelöscht werden.')
        return path

    def original(self, asset):
        parts=str(asset).split('/')
        if len(parts)!=2 or parts[0] not in ('MOSS','Qwen-Image','TTS') or not re.fullmatch(r'[A-Za-z0-9_-]+\.'+('wav' if parts[0]=='TTS' else 'png'),parts[1]):return None
        return self.confined(self.outputs/parts[0]/parts[1],self.outputs/parts[0])

    def delete(self, chat, jobs=None, job_ids=()):
        requests=chat_media_requests(chat)
        tokens={r['id'] for r in requests if isinstance(r.get('id'),str) and re.fullmatch('[0-9a-f]{32}',r['id'])}
        originals=set();files=set()
        with self.groups.store.connect() as db:
            ownership=dict(db.execute('SELECT image,scope FROM gallery_chat_assets'))
        assets={asset for asset,scope in ownership.items() if scope==self.scope}
        for request in requests:
            if request.get('asset'):assets.add(request['asset'])
            token=request.get('id')
            if not isinstance(token,str) or token not in tokens:continue
            copy=self.confined(self.exports/(token+('.wav' if request.get('type')=='voice' else '.png')),self.exports)
            sidecar=self.confined(copy.with_suffix('.meta'),self.exports)
            if sidecar.is_file():
                try:record=json.loads(sidecar.read_text(encoding='utf-8'))
                except (OSError,ValueError):record={}
                if isinstance(record,dict) and isinstance(record.get('source'),str):assets.add(record['source'])
            files.update([copy,sidecar])
        # Workers stamp ownership before publication, so even a cancelled result is found.
        for model in ('MOSS','Qwen-Image','TTS'):
            folder=self.outputs/model
            if not folder.exists():continue
            sidecars={sidecar for token in tokens for sidecar in folder.glob('*_'+token+'_*.meta')}
            for sidecar in sidecars:
                self.confined(sidecar,folder)
                try:record=json.loads(sidecar.read_text(encoding='utf-8'))
                except (OSError,ValueError):continue
                if isinstance(record,dict) and isinstance(record.get('owner'),dict) and record['owner'].get('scope')==self.scope:
                    assets.add(model+'/'+sidecar.with_suffix('.wav' if model=='TTS' else '.png').name)
            for token in tokens:
                for path in folder.glob('*'+token+'*'):
                    if re.fullmatch(r'\.?\d{8}-\d{6}_'+token+r'_[0-9a-f]{12}\.(?:png|wav|meta)(?:\.(?:tmp|part))?',path.name):
                        files.add(self.confined(path,folder))
        for asset in assets:
            if asset in ownership and ownership[asset]!=self.scope:continue
            path=self.original(asset)
            if path is None:continue
            originals.add(asset);files.update([path,path.with_suffix('.meta')])
        if self.scope.startswith('roleplay:'):
            identity=self.scope.split(':')[1]
            files.update(self.exports/(identity+suffix) for suffix in ('.memory.json','.memory.tmp'))
        caches=[]
        for base in (self.root/'inference/MOSS/cache/moss-runs',self.root/'inference/MOSS/cache/live-previews'):
            base=base.resolve()
            if not base.is_relative_to(self.root/'inference'):raise ValueError('Ungültiger Vorschauordner.')
            for token in tokens:
                folder=base/token
                if folder.exists():
                    if folder.resolve().parent!=base:raise ValueError('Verknüpfte Vorschauordner können nicht gelöscht werden.')
                    caches.append(folder)
        # Resolve and validate every target before removing any of them.
        for path in files:self.confined(path,path.parent)
        for asset in originals:self.thumbnails.remove(asset)
        for path in files:path.unlink(missing_ok=True)
        with self.groups.store.connect() as db:
            for asset in originals:
                db.execute('DELETE FROM gallery_members WHERE image=?',(asset,))
                db.execute('DELETE FROM gallery_order WHERE item=?',(asset,))
            db.execute('DELETE FROM gallery_chat_assets WHERE scope=?',(self.scope,))
            db.execute('DELETE FROM gallery_groups WHERE id NOT IN (SELECT group_id FROM gallery_members)')
            db.execute("DELETE FROM gallery_order WHERE item LIKE 'group:%' AND substr(item,7) NOT IN (SELECT id FROM gallery_groups)")
        # A chat request's staging and preview directories use its server-generated token.
        for folder in caches:shutil.rmtree(folder)
        if jobs:
            removed={str(path.resolve()) for path in files}
            for model,result in list(jobs.state['results'].items()):
                touched=any(str(Path(path).resolve()) in removed for key in ('images','files') for path in result.get(key,[]))
                for key in ('images','files'):
                    result[key]=[path for path in result.get(key,[]) if str(Path(path).resolve()) not in removed]
                if touched and not result.get('images') and not result.get('files'):jobs.state['results'].pop(model)
            if jobs.state['id'] in job_ids:
                jobs.state.update(prompt='[Gelöschtes Gespräch]',preview=None)
            jobs._save()
        return len(originals)
