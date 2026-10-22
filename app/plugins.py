"""Opt-in local ZIP plugins. Discovery never imports plugin code."""
import hashlib
import importlib.util
import json
import re
import sys
import threading
import zipfile
from pathlib import Path, PurePosixPath
from app.paths import PROJECT


class PluginManager:
    def __init__(self, studio, root=PROJECT):
        self.studio, self.root = studio, Path(root)
        self.directory = self.root / 'plugins'
        self.directory.mkdir(exist_ok=True)
        self.loaded = {}
        self.lock = threading.RLock()

    @staticmethod
    def inspect(path):
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries)>1000 or sum(item.file_size for item in entries)>50*1024*1024:
                raise ValueError('Plugin-ZIP ist zu groß.')
            for item in entries:
                name = PurePosixPath(item.filename.replace('\\','/'))
                if (name.is_absolute() or '..' in name.parts or ':' in str(name)
                        or (item.external_attr >> 16) & 0o170000 == 0o120000
                        or item.flag_bits & 1):
                    raise ValueError('Ungültiger ZIP-Pfad oder Dateityp.')
            manifest = json.loads(archive.read('plugin.json'))
            if not re.fullmatch(r'[a-z][a-z0-9-]{1,47}',manifest.get('id','')):
                raise ValueError('Ungültige Plugin-ID.')
            if manifest.get('api_version') != 1 or manifest.get('group') not in ('image','chat','audio-group'):
                raise ValueError('Plugin benötigt API-Version 1 und eine gültige Kategorie.')
            for field in ('entry','script','style'):
                name = manifest.get(field)
                if field!='style' or name:
                    if not isinstance(name,str) or name not in archive.namelist():
                        raise ValueError('Plugin-Datei fehlt: '+field)
            if not manifest.get('name') or not manifest.get('version'):
                raise ValueError('Plugin-Name und Version fehlen.')
            return manifest

    def discover(self):
        result={}
        for path in sorted(self.directory.glob('*.zip')):
            try:
                manifest=self.inspect(path)
                if manifest['id'] in result: raise ValueError('Plugin-ID ist mehrfach vorhanden.')
                result[manifest['id']]=dict(manifest,archive=path)
            except (OSError,ValueError,KeyError,zipfile.BadZipFile):
                continue
        return result

    def snapshot(self):
        enabled=self.studio.settings.preferences.get('plugins',{})
        return [dict(id=identity,name=item['name'],version=item['version'],group=item['group'],
            description=item.get('description',''),enabled=bool(enabled.get(identity)),
            archive=item['archive'].name,has_style=bool(item.get('style')))
            for identity,item in self.discover().items()]

    def toggle(self, identity, enabled):
        if identity not in self.discover(): raise ValueError('Plugin-ZIP nicht gefunden oder ungültig.')
        # Load first so a bad plugin cannot leave a misleading enabled setting.
        if enabled: self._load(identity)
        with self.studio.settings.lock:
            self.studio.settings.preferences.setdefault('plugins',{})[identity]=bool(enabled)
            self.studio.settings._save_preferences()
        if not enabled and identity in self.loaded:
            callback=getattr(self.loaded[identity]['service'],'on_disable',None)
            if callback: callback()
        return self.snapshot()

    def _load(self, identity):
        with self.lock:
            manifest=self.discover().get(identity)
            if not manifest: raise ValueError('Plugin nicht verfügbar.')
            digest=hashlib.sha256(manifest['archive'].read_bytes()).hexdigest()
            if identity in self.loaded and self.loaded[identity]['digest']==digest:
                return self.loaded[identity]
            previous=self.loaded.get(identity)
            if previous:
                if self.studio.settings.preferences.get('plugins',{}).get(identity):
                    # Keep backend and UI on the same running version until an explicit reload.
                    # Replacing a ZIP must not break existing conversations or asset requests.
                    return previous
                shutdown=getattr(previous['service'],'shutdown',None)
                if shutdown:shutdown()
            directory=self.root/'data/plugin-cache'/identity/digest
            if not (directory/manifest['entry']).is_file():
                directory.mkdir(parents=True,exist_ok=True)
                with zipfile.ZipFile(manifest['archive']) as archive:
                    for member in archive.infolist():
                        target=directory.joinpath(*PurePosixPath(member.filename.replace('\\','/')).parts)
                        if not target.resolve().is_relative_to(directory.resolve()): raise ValueError('Ungültiger Plugin-Pfad.')
                        if member.is_dir(): target.mkdir(parents=True,exist_ok=True)
                        else:
                            target.parent.mkdir(parents=True,exist_ok=True)
                            target.write_bytes(archive.read(member))
            name='opengym_plugin_'+identity.replace('-','_')+'_'+digest[:12]
            spec=importlib.util.spec_from_file_location(name,directory/manifest['entry'],submodule_search_locations=[str(directory)])
            module=importlib.util.module_from_spec(spec);sys.modules[name]=module
            spec.loader.exec_module(module)
            context=PluginContext(self,identity)
            service=module.create(context)
            self.loaded[identity]=dict(digest=digest,manifest=manifest,directory=directory,service=service)
            return self.loaded[identity]

    def active(self, identity):
        if not self.studio.settings.preferences.get('plugins',{}).get(identity):
            raise ValueError('Plugin ist ausgeschaltet. In den Einstellungen aktivieren.')
        return self._load(identity)

    def asset(self, identity, name):
        item=self.active(identity)
        field={'ui.js':'script','ui.css':'style'}.get(name)
        if not field or not item['manifest'].get(field): raise ValueError('Plugin-Asset nicht verfügbar.')
        return item['directory']/item['manifest'][field]


class PluginContext:
    """Version 1 plugin API; model access remains behind OpenGym's registry."""
    api_version=1
    def __init__(self, manager, identity):
        self.id,self.root=identity,manager.root
        self.studio=manager.studio
        self.data=self.root/'data/plugin-data'/identity
        self.data.mkdir(parents=True,exist_ok=True)
        self.outputs=self.root/'outputs/plugins'/identity
        self.outputs.mkdir(parents=True,exist_ok=True)
        self.models=self.studio.models
        self.jobs=self.studio.jobs
        self.privacy=getattr(self.studio,'privacy',None)
        from app.model_tasks import ModelTasks
        self.tasks=ModelTasks(self)
    def prepare(self, engine): self.studio.prepare_engine(engine)
    def enabled(self): return bool(self.studio.settings.preferences.get('plugins',{}).get(self.id))
