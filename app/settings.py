"""Local model settings, protected download access and optional Tailscale access."""
import copy
import hashlib
import json
import os
import re
import socket
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from app.credentials import Credentials
from app.model_catalog import CATALOG
from app.model_files import installation_manifest

ROOT = Path(__file__).resolve().parents[1]


class Settings:
    def __init__(self, studio):
        self.studio = studio
        from app.models.colibri_service import ColibriTests
        self.colibri=ColibriTests(studio)
        self.credentials = Credentials()
        self.path = ROOT / "data" / "settings.json"
        (ROOT / "data" / "logs").mkdir(parents=True,exist_ok=True)
        self.lock = threading.RLock()
        self.installer = None
        self.install_file = ROOT / "data" / "install-queue.json"
        try: self.preferences = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.preferences = {"tailscale":{"enabled": (ROOT/"inference/MOSS/phone-access.json").is_file()}}
            self._save_preferences()
        try: self.queue = json.loads(self.install_file.read_text(encoding="utf-8"))
        except (OSError, ValueError): self.queue = []
        for item in self.queue:
            if item["status"] in ("running", "waiting"):
                item["status"] = "queued"
        threading.Thread(target=self._install_loop,daemon=True,name="local-model-installer").start()

    def _save_preferences(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        temporary=self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.preferences,ensure_ascii=False,indent=2),encoding="utf-8")
        temporary.replace(self.path)

    def _save_queue(self):
        temporary=self.install_file.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.queue,ensure_ascii=False,indent=2),encoding="utf-8")
        temporary.replace(self.install_file)

    def snapshot(self):
        models=self.studio.models.snapshot()
        by_id={item["id"]:item for item in models["providers"]}
        tailscale=copy.deepcopy(self.preferences["tailscale"])
        tailscale["installed"]=bool(shutil.which("tailscale.exe") or
            (Path(os.environ.get("ProgramFiles","C:/Program Files"))/"Tailscale/tailscale.exe").is_file())
        try:
            phone=json.loads((ROOT/"inference/MOSS/phone-access.json").read_text(encoding="utf-8-sig"))
            tailscale["url"]=phone.get("url","") if tailscale["enabled"] else ""
        except (OSError,ValueError):tailscale["url"]=""
        with self.lock:
            return {"local_only":True,"models":models,"credentials":self.credentials.public(),
                "catalog":[dict(item,installed=by_id.get(item["id"],{}).get("installed",False)) for item in CATALOG
                    if not item.get("opt_in") or self.uncensored or by_id.get(item["id"],{}).get("installed")],
                "uncensored":self.uncensored,
                "install_queue":copy.deepcopy(self.queue),"tailscale":tailscale,
                "orchestration":self.studio.orchestration.snapshot() if hasattr(self.studio,'orchestration') else None,
                "plugins":self.studio.plugins.snapshot() if hasattr(self.studio,'plugins') else [],
                "colibri_tests":self.colibri.snapshot()}

    @property
    def uncensored(self):
        return bool(self.preferences.get("uncensored"))

    def show_uncensored(self, enabled, accepted=False):
        """Offer the opt-in models. Installed ones stay usable when they are hidden again."""
        if enabled and not accepted:raise ValueError("Bitte zuerst den Sicherheitshinweis bestätigen.")
        optional=json.loads((ROOT/"config/models.optional.json").read_text(encoding="utf-8"))["providers"]
        with self.lock:
            if not enabled and any(q["model"] in optional and q["status"] in ("queued","waiting","running") for q in self.queue):
                raise ValueError("Bitte zuerst die laufende Installation abwarten.")
            self.studio.models.offer(optional,enabled)
            self.preferences["uncensored"]=bool(enabled)
            self._save_preferences()
        return self.snapshot()

    def install(self, identity):
        item=next((entry for entry in CATALOG if entry["id"]==identity),None)
        if identity=='colibri-runtime':item={'id':identity,'kind':'colibri-runtime'}
        if not item: raise ValueError("Modell ist nicht im lokalen Katalog.")
        if item.get("opt_in") and not self.uncensored:raise ValueError("Bitte zuerst unzensierte Modelle in den Einstellungen einblenden.")
        if item.get('external'):raise ValueError('Bitte den vorhandenen lokalen Modellordner verknüpfen. DeepSeek wird nicht erneut heruntergeladen.')
        if item.get("gated") and not self.credentials.has("huggingface"):
            raise ValueError("Bitte unter Zugänge den Hugging-Face-Token hinterlegen und die Modellbedingungen selbst akzeptieren.")
        with self.lock:
            if any(entry["model"]==identity and entry["status"] in ("queued","waiting","running") for entry in self.queue):
                return {"queued":True}
            self.queue.append({"id":uuid.uuid4().hex,"model":identity,"status":"queued","created_at":time.time()})
            self._save_queue()
        return {"queued":True}

    def _install_loop(self):
        while True:
            time.sleep(2)
            with self.lock:
                item=next((entry for entry in self.queue if entry["status"] in ("queued","waiting")),None)
                if not item: continue
                with socket.socket() as probe:
                    if probe.connect_ex(("127.0.0.1",8877))==0:
                        item["status"]="waiting";self._save_queue();continue
                item["status"]="running";self._save_queue()
            try:
                catalog=next((entry for entry in CATALOG if entry["id"]==item["model"]),{"kind":"colibri-runtime" if item['model']=='colibri-runtime' else "llm-runtime"})
                python=next((ROOT/"inference/MOSS/runtime").glob("cpython-3.12.*-windows-x86_64-none/python.exe"))
                kind=catalog["kind"]
                if kind == 'fast-llm':
                    command=["powershell.exe","-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass","-File",str(ROOT/'inference/LLM/install-text.ps1'),'-Manifest',catalog.get('manifest','fast-text-manifest.json')]
                elif kind == 'curated-llm':
                    command=[str(python),'-s','-u',str(ROOT/'inference/LLM/install_gguf.py'),'--provider',item['model'],'--wait']
                elif kind in ('colibri-laya','colibri-runtime'):
                    command=[str(python),'-s','-u',str(ROOT/'inference/Colibri/install.py'),'--target','laya' if kind=='colibri-laya' else 'runtime']
                elif kind in ("moss","qwen-image","qwen-image-uncensored","llm","llm-runtime"):
                    package={"moss":"MOSS","qwen-image":"Qwen-Image","qwen-image-uncensored":"Qwen-Image","llm":"LLM","llm-runtime":"LLM"}[kind]
                    command=["powershell.exe","-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass","-File",str(ROOT/'inference'/package/"install.ps1")]
                    if kind=="llm-runtime": command.append("-RuntimeOnly")
                    if kind=="qwen-image-uncensored": command.append("-Uncensored")
                elif kind=="tts": command=[str(python),"-s","-u",str(ROOT/"inference/TTS/install.py")]
                else: command=[str(python),"-s","-u",str(ROOT/"inference/Audio/install.py"),"--target",kind]
                with (ROOT/"data/logs/model-installer.log").open("a",encoding="utf-8") as log:
                    self.installer=subprocess.Popen(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
                        creationflags=subprocess.CREATE_NO_WINDOW)
                    from llm_engine import ProcessJob
                    owned=ProcessJob(self.installer)
                    try: code=self.installer.wait()
                    finally: owned.close()
                if code: raise RuntimeError("Installation fehlgeschlagen. data/logs/model-installer.log prüfen.")
                if kind=="medium" and item["model"] not in self.studio.models.config["providers"]:
                    spec=self.studio.models.spec(identity="stable-small-music")
                    spec.pop("id");spec.update(label=catalog["label"],capabilities=catalog["roles"],custom=True)
                    spec["settings"].update(weights="models/Stable-Audio/medium",max_duration=380)
                    self.studio.models.add(item["model"],spec)
                item["status"]="completed"
            except Exception as error:
                item.update(status="failed",error=str(error))
            finally:
                self.installer=None
                with self.lock: self._save_queue()

    def add_local(self, data):
        """Register compatible weights already placed inside OpenWeights."""
        label=str(data.get("label","")).strip()
        if not 1<=len(label)<=80: raise ValueError("Bitte einen Modellnamen mit 1–80 Zeichen eingeben.")
        spec=self.studio.models.spec(identity=data["template"])
        spec.pop("id");spec.update(label=label,custom=True)
        identity="local-"+uuid.uuid4().hex[:12]
        path=Path(str(data.get("path","")).strip())
        if not path.is_absolute(): path=ROOT/path
        path=path.resolve()
        adapter=spec['adapter'].split(':')[1]
        if adapter=='colibri':
            raw=str(data.get('path',''))
            if not raw or '://' in raw or raw.startswith(('\\\\','//')) or not path.is_dir():
                raise ValueError('Bitte einen vorhandenen lokalen Colibri-Modellordner auswählen.')
        elif not path.is_relative_to((ROOT/'models').resolve()) or not path.exists():
            raise ValueError("Gewichte bitte zuerst in einen Unterordner von OpenWeights/models legen.")
        relative=path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)
        if adapter=='colibri':
            spec['settings']['weights']=relative
            for field in ('ram_gb','context_size','threads'):
                if data.get(field) is not None:spec['settings'][field]=int(data[field])
            from app.models.colibri import ColibriEngine
            candidate=ColibriEngine(**spec['settings'])
            try:
                if candidate.family=='deepseek_v4':
                    config=json.loads((path/'config.json').read_text(encoding='utf-8'))
                    if config.get('model_type')!='deepseek_v4':raise ValueError('Bitte einen DeepSeek-V4-Safetensors-Ordner wählen.')
                elif not (path/'rl_agent_config.json').is_file():raise ValueError('Bitte einen Laya-Modellordner wählen.')
            finally:candidate.unload()
        elif adapter in ("moss","audio"):
            if not path.is_dir(): raise ValueError("Bitte den Modellordner auswählen.")
            spec["settings"]["weights"]=relative
            if adapter=="audio" and not installation_manifest(path).is_file():
                files=[]
                for file in path.rglob("*.safetensors"):
                    with file.open("rb") as stream: digest=hashlib.file_digest(stream,"sha256").hexdigest()
                    files.append({"path":file.relative_to(path).as_posix(),"bytes":file.stat().st_size,"sha256":digest})
                if not files: raise ValueError("Keine Safetensors-Gewichte im Modellordner gefunden.")
                receipt=installation_manifest(path);receipt.parent.mkdir(parents=True,exist_ok=True)
                receipt.write_text(json.dumps({"repo":"local","revision":identity,"files":files,"verified":True},indent=2),encoding="utf-8")
        elif adapter in ("llama_cpp", "resident_text"):
            if path.suffix.lower()!=".gguf": raise ValueError("Bitte eine lokale GGUF-Datei angeben.")
            with path.open("rb") as stream:
                if stream.read(4)!=b"GGUF": raise ValueError("Die Datei enthält kein gültiges GGUF-Modell.")
            with path.open("rb") as stream: digest=hashlib.file_digest(stream,"sha256").hexdigest()
            directory=ROOT/"data/model-manifests"/identity;directory.mkdir(parents=True,exist_ok=True)
            manifest={"model":identity,"display_name":label,"quantization":"local GGUF","files":[{
                "name":path.name,"destination":os.path.relpath(path,directory),"size":path.stat().st_size,"sha256":digest}]}
            (directory/"model-manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
            (directory/"installation-ready.json").write_text(json.dumps({"model_sha256":digest}),encoding="utf-8")
            spec["settings"]["manifest_path"]=(directory/"model-manifest.json").relative_to(ROOT).as_posix()
            if not (ROOT/"inference/LLM/runtime/llama-server.exe").is_file():
                with self.lock:
                    if not any(q["model"]=="llama-runtime" and q["status"] in ("queued","waiting","running") for q in self.queue):
                        self.queue.append({"id":uuid.uuid4().hex,"model":"llama-runtime","status":"queued","created_at":time.time()})
                        self._save_queue()
        elif adapter=="qwen_tts":
            config=json.loads((path/"config.json").read_text(encoding="utf-8"))
            mode={"custom_voice":"preset","voice_design":"design","base":"clone"}.get(config.get("tts_model_type"))
            if not mode: raise ValueError("Dieses Verzeichnis enthält kein kompatibles Qwen3-TTS-Modell.")
            spec["settings"].setdefault("model_paths",{})[mode]=relative
        elif adapter=="qwen_image":
            # ComfyUI resolves filenames under its three local model directories.
            files=data.get("model_files") or {}
            if set(files)!={"dit","encoder","vae"} or not all(files.values()): raise ValueError("Bitte DiT, Textencoder und VAE angeben.")
            for role,folder in (("dit","diffusion_models"),("encoder","text_encoders"),("vae","vae")):
                target=(ROOT/"models/Qwen-Image"/folder/files[role]).resolve()
                if not target.is_relative_to((ROOT/"models/Qwen-Image"/folder).resolve()) or not target.is_file():
                    raise ValueError("Modell-Datei fehlt im lokalen ComfyUI-Modellordner: "+role)
            spec["settings"]["model_files"]=files
        else: raise ValueError("Kein unterstützter lokaler Adapter.")
        return self.studio.models.add(identity,spec)

    def browse(self, value=""):
        path=(ROOT/str(value or "")).resolve()
        root=ROOT.resolve(); models=(ROOT/'models').resolve()
        if path.is_relative_to(models):
            logical=ROOT/'models'/path.relative_to(models)
        elif path.is_relative_to(root):
            logical=ROOT/path.relative_to(root)
        else:
            raise ValueError("Bitte einen Modellordner innerhalb von OpenWeights auswählen.")
        if not path.is_dir():
            raise ValueError("Bitte einen Modellordner innerhalb von OpenWeights auswählen.")
        entries=[]
        for item in path.iterdir():
            if ((item.is_symlink() or item.is_junction()) and item != root/'models') or item.name.startswith("."): continue
            if item.is_dir() or item.suffix.lower()==".gguf":
                entries.append({"name":item.name,"path":(logical/item.name).relative_to(ROOT).as_posix(),"directory":item.is_dir()})
        return {"path":logical.relative_to(ROOT).as_posix() if logical!=ROOT else "",
            "parent":logical.parent.relative_to(ROOT).as_posix() if logical!=ROOT else None,
            "entries":sorted(entries,key=lambda item:(not item["directory"],item["name"].lower()))[:300]}

    def tailscale(self, enabled):
        with self.lock:
            previous=self.preferences["tailscale"]["enabled"]
            self.preferences["tailscale"]["enabled"]=bool(enabled)
            self._save_preferences()
        args=["powershell.exe","-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass","-File",str(ROOT/"inference/MOSS/tailscale.ps1")]
        if not enabled: args.append("-Disable")
        try:
            result=subprocess.run(args,cwd=ROOT,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=70,
                creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode:raise RuntimeError("Tailscale connect failed")
        except (OSError,RuntimeError,subprocess.TimeoutExpired):
            with self.lock:
                self.preferences["tailscale"]["enabled"]=previous
                self._save_preferences()
            raise ValueError("Tailscale konnte nicht verbunden werden. Bitte Tailscale auf diesem PC anmelden und erneut verbinden.")
        return self.snapshot()
