"""Small local API bridge; the web UI never imports a second PyTorch runtime."""
import atexit
import base64
import contextlib
import hashlib
import json
import os
import re
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import sys
import websocket
from pathlib import Path
from image_inputs import normalize_image

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1]))
from app.output_store import publish_image
OUTPUT_DIR = ROOT.parents[1] / "outputs" / "Qwen-Image"
ENGINE_OUTPUT_DIR = ROOT / "cache" / "comfy-output"
DIT = "qwen_image_2.1_int8_convrot.safetensors"
ENCODER = "qwen3vl_8b_int8_convrot.safetensors"
VAE = "qwen_image_2.1_vae_bf16.safetensors"
SIZES = {"Preview · 768": 768, "Standard · 1024": 1024, "Detailed · 1280": 1280, "Large · 1536": 1536}


def installation_ready():
    try:
        manifest = json.loads((ROOT / "model-manifest.json").read_text(encoding="utf-8"))
        return (ROOT / "installation-ready.json").is_file() and all(
            (ROOT.parents[1] / "models" / "Qwen-Image" / f["path"]).stat().st_size == f["bytes"] for f in manifest["files"])
    except (OSError, KeyError, ValueError):
        return False


def history():
    return [str(p) for p in sorted(OUTPUT_DIR.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)
            if not p.name.startswith("input-")][:40]


def graph(prompt, names, resolution, steps, seed, model_files=None):
    files = dict(dit=DIT, encoder=ENCODER, vae=VAE)
    files.update(model_files or {})
    g = {
        "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": files["dit"], "weight_dtype": "default"}},
        "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": files["encoder"], "type": "qwen_image", "device": "default"}},
        "vae": {"class_type": "VAELoader", "inputs": {"vae_name": files["vae"]}},
        "enc": {"class_type": "TextEncodeQwenImage21", "inputs": {
            "clip": ["clip", 0], "prompt": prompt, "negative_prompt": "", "resolution": resolution, "vae": ["vae", 0]}},
        "cache": {"class_type": "QwenImage21Cache", "inputs": {"model": ["unet", 0], "device": "auto", "dtype": "default"}},
        "sampler": {"class_type": "KSampler", "inputs": {
            "model": ["cache", 0], "seed": seed, "steps": steps, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple",
            "positive": ["enc", 0], "negative": ["enc", 1], "latent_image": ["enc", 2], "denoise": 1.0}},
        "decode": {"class_type": "VAEDecode", "inputs": {"samples": ["sampler", 0], "vae": ["vae", 0]}},
        "save": {"class_type": "SaveImage", "inputs": {"images": ["decode", 0], "filename_prefix": "edits/edited"}},
    }
    for index, name in enumerate(names, 1):
        key = f"load{index}"
        g[key] = {"class_type": "LoadImage", "inputs": {"image": name}}
        g["enc"]["inputs"][f"images.image_{index}"] = [key, 0]
    return g


class Editor:
    def __init__(self, port=8189, model_files=None):
        self.model_files = model_files
        self.port = port
        self.log_path=ROOT/'logs'/('engine.log' if port==8189 else f'engine-{port}.log')
        self.base = f"http://127.0.0.1:{port}"
        self.process = None
        self.log = None
        self.sensitive = False
        self.lock = threading.RLock()
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        atexit.register(self.unload)

    def installed(self):
        if not self.model_files:
            return installation_ready()
        files = dict(dit=DIT, encoder=ENCODER, vae=VAE)
        files.update(self.model_files)
        locations = {"dit": "diffusion_models", "encoder": "text_encoders", "vae": "vae"}
        try:
            return (ROOT / "installation-ready.json").is_file() and all(
                (ROOT.parents[1] / "models" / "Qwen-Image" / locations[key] / name).is_file()
                and (ROOT.parents[1] / "models" / "Qwen-Image" / locations[key] / name).stat().st_size > 0
                for key, name in files.items())
        except (KeyError, OSError):
            return False

    def request(self, path, payload=None, timeout=15):
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(self.base + path, data=body,
                                         headers={"Content-Type": "application/json"} if body is not None else {})
        try:
            with self.opener.open(request, timeout=timeout) as response:
                data = response.read()
                return json.loads(data) if data else {}
        except urllib.error.HTTPError as exc:
            try:
                error = json.load(exc)
                details = [error.get("error", {}).get("message", str(exc))]
                for node in error.get("node_errors", {}).values():
                    details.extend(f"{e.get('message', '')}: {e.get('details', '')}" for e in node.get("errors", []))
                raise RuntimeError(" · ".join(details)) from exc
            except ValueError:
                raise RuntimeError(f"The local image engine returned HTTP {exc.code}.") from exc

    def alive(self):
        try:
            return bool(self.request("/system_stats", timeout=1))
        except (OSError, RuntimeError):
            return False

    def ensure(self, progress, sensitive=False):
        if sensitive and not self.sensitive and self.process and self.process.poll() is None:
            self.unload()
        if self.process and self.process.poll() is None and self.alive():
            return
        if not self.installed():
            raise RuntimeError("Qwen is still installing. Use Settings > Models to finish or resume installation.")
        if self.alive():
            raise RuntimeError(f"Port {self.port} is occupied. Stop the other Qwen editor before starting this one.")
        candidates = sorted((ROOT / "runtime").glob("cpython-3.12.*-windows-x86_64-none/python.exe"), reverse=True)
        if not candidates:
            raise RuntimeError("The private Qwen Python runtime is missing. Use Settings > Models.")
        (ROOT / "logs").mkdir(exist_ok=True)
        if self.log:
            self.log.close()
        self.sensitive = sensitive
        self.log = open(os.devnull,"w",encoding='utf-8') if sensitive else self.log_path.open("w", encoding="utf-8")
        self.process = subprocess.Popen([str(candidates[0]), "-s", "-u", str(ROOT / "engine_boot.py"),
                                         str(os.getpid()), str(self.port)], cwd=ROOT,
                                        stdout=self.log, stderr=subprocess.STDOUT,
                                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError("The image engine could not start. See Qwen-Image/logs/engine.log.")
            if self.alive():
                return
            progress(0, desc="Starting Qwen’s local image engine…")
            time.sleep(0.75)
        self.unload()
        raise RuntimeError("The image engine took too long to start. See Qwen-Image/logs/engine.log.")

    def unload(self):
        with self.lock:
            if self.process and self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=10)
            self.process = None
            self.sensitive = False
            if self.log:
                self.log.close()
                self.log = None
        return "Qwen released from memory. It will load again when you edit an image."

    def cancel(self):
        # Do not take the generation lock: cancellation must work while a job is running.
        if self.process and self.process.poll() is None:
            try:
                self.request("/interrupt", {})
            except (OSError, RuntimeError):
                pass
        return "Stopping the current edit…"

    def edit(self, images, prompt, resolution, steps, seed, progress, preview=None):
        from PIL import Image, PngImagePlugin
        if not prompt.strip():
            raise ValueError("Describe the change you want to make.")
        if not images or not images[0]:
            raise ValueError("Upload an image to edit first.")
        if len(images) > 10:
            raise ValueError("Use at most ten reference images.")
        with self.lock, contextlib.ExitStack() as resources:
            started = time.monotonic()
            tag = uuid.uuid4().hex
            OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
            names, inputs = [], []
            for index, file in enumerate(images, 1):
                name = f"edit-{tag}-{index}.png"
                decoded = normalize_image(file, ROOT / "inputs" / name)
                names.append(name)
                inputs.append({"name": Path(file).name, "saved_as": f"inputs/{name}",
                               "sha256": hashlib.sha256((ROOT / "inputs" / name).read_bytes()).hexdigest(),
                               "original_format": decoded["format"]})
            self.ensure(progress)
            client_id = f"studio-{tag}"
            preview_socket = None
            if preview is not None:
                preview_socket = websocket.create_connection(
                    f"ws://127.0.0.1:{self.port}/ws?clientId={client_id}", timeout=5,
                    http_no_proxy=["127.0.0.1", "localhost"])
                preview_socket.settimeout(0.02)
                resources.callback(lambda: preview_socket.close(timeout=0.1))
            workflow = graph(prompt.strip(), names, int(resolution), int(steps), int(seed), self.model_files)
            reply = self.request("/prompt", {"prompt": workflow, "client_id": client_id})
            prompt_id = reply["prompt_id"]
            deadline = time.monotonic() + 3600
            log_path = self.log_path
            log_start = log_path.stat().st_size
            preview_step = 0
            while time.monotonic() < deadline:
                if not self.process or self.process.poll() is not None:
                    raise RuntimeError("The image engine stopped. See Qwen-Image/logs/engine.log.")
                entries = self.request(f"/history/{prompt_id}")
                if preview_socket is not None:
                    while True:
                        try:
                            frame = preview_socket.recv()
                        except websocket.WebSocketTimeoutException:
                            break
                        if isinstance(frame, str):
                            message = json.loads(frame)
                            data = message.get("data", {})
                            if message.get("type") == "progress" and data.get("prompt_id") == prompt_id and data.get("node") == "sampler":
                                preview_step = int(data["value"])
                        elif isinstance(frame, bytes) and len(frame) > 8 and int.from_bytes(frame[:4], "big") == 1 and preview_step:
                            folder = ROOT / "cache" / "live-previews" / prompt_id
                            folder.mkdir(parents=True, exist_ok=True)
                            frame_path = folder / f"{preview_step:04d}.jpg"
                            temporary = frame_path.with_suffix(".tmp")
                            temporary.write_bytes(frame[8:])
                            temporary.replace(frame_path)
                            preview(str(frame_path), preview_step, int(steps))
                if prompt_id in entries:
                    entry = entries[prompt_id]
                    status = entry.get("status", {})
                    if status.get("status_str") == "error":
                        message = "The edit failed. See Qwen-Image/logs/engine.log."
                        for kind, data in status.get("messages", []):
                            if kind == "execution_interrupted":
                                raise RuntimeError("Edit cancelled.")
                            if kind == "execution_error":
                                message = data.get("exception_message", message).strip()
                        raise RuntimeError(message)
                    if status.get("completed"):
                        break
                with log_path.open("rb") as log:
                    log.seek(max(log_start, log_path.stat().st_size - 4096))
                    tail = log.read().decode("utf-8", errors="replace")
                matches = [m for m in re.findall(r"(\d+)%\|[^\r\n]*?(\d+)/(\d+)", tail)
                           if int(m[2]) == int(steps)]
                if matches:
                    _, step, total = matches[-1]
                    step = max(int(step), preview_step)
                    progress(min(0.96, 0.1 + 0.84 * int(step) / max(1, int(total))),
                             desc=f"Editing image · step {step}/{total}")
                elif preview_step:
                    progress(min(0.96, 0.1 + 0.84 * preview_step / int(steps)),
                             desc=f"Editing image · step {preview_step}/{int(steps)}")
                else:
                    progress(0.05, desc="Loading models and reading your reference image…")
                time.sleep(0.75)
            else:
                self.cancel()
                raise RuntimeError("This edit exceeded one hour and was stopped.")
            saved = entry.get("outputs", {}).get("save", {}).get("images", [])
            if not saved:
                raise RuntimeError("The engine completed without an image.")
            result = saved[0]
            source = (ENGINE_OUTPUT_DIR / result.get("subfolder", "") / result["filename"]).resolve()
            if not source.is_relative_to(ENGINE_OUTPUT_DIR.resolve()):
                raise RuntimeError("Invalid output path returned by the engine.")
            with Image.open(source) as output:
                metadata = {"model": "Qwen-Image-2.1", "weights": (self.model_files or {}).get("dit", DIT), "prompt": prompt.strip(),
                            "seed": int(seed), "steps": int(steps), "resolution": int(resolution),
                            "width": output.width, "height": output.height, "references": inputs,
                            "seconds": round(time.monotonic() - started, 1), "cfg": 1.0,
                            "sampler": "euler", "scheduler": "simple", "prompt_id": prompt_id}
                if not self.model_files and (ROOT / "model-manifest.json").is_file():
                    manifest = json.loads((ROOT / "model-manifest.json").read_text(encoding="utf-8"))
                    metadata.update(repo=manifest["repo"], revision=manifest["revision"], engine_commit=manifest["engine_commit"])
            destination, sidecar = publish_image(source, "Qwen-Image", metadata, workflow)
            source.unlink()
            progress(1, desc="Image saved")
            return destination, [destination, sidecar], metadata

    def compose(self, images, prompt, resolution, steps, seed, progress, private=False):
        """Reference composition without plaintext uploads, saved intermediates or previews."""
        if not 2 <= len(images) <= 10 or not prompt.strip():
            raise ValueError('Composition needs a scene and one to nine character references.')
        with self.lock:
            self.ensure(progress,sensitive=private)
            # A worker started before the OpenGym memory nodes were introduced must reload.
            if not self.request('/object_info/OpenGymMemoryImage'):
                self.unload();self.ensure(progress,sensitive=private)
            workflow=graph(prompt,list(range(len(images))),int(resolution),int(steps),int(seed),self.model_files)
            for index,raw in enumerate(images,1):
                if len(raw)>32_000_000:raise ValueError('Reference image exceeds the size limit.')
                workflow['load'+str(index)]={'class_type':'OpenGymMemoryImage','inputs':{'data':base64.b64encode(raw).decode('ascii')}}
            workflow['save']={'class_type':'OpenGymMemoryResult','inputs':{'images':['decode',0]}}
            try:
                reply=self.request('/prompt',{'prompt':workflow,'client_id':'opengym-'+uuid.uuid4().hex},timeout=60)
            except Exception:
                if private:raise RuntimeError('Die geschützte Figurenkomposition konnte nicht gestartet werden.') from None
                raise
            prompt_id=reply['prompt_id'];deadline=time.monotonic()+3600
            try:
                while time.monotonic()<deadline:
                    progress(.1,desc='Figurenreferenzen werden mit Qwen Image eingearbeitet …')
                    if not self.process or self.process.poll() is not None:
                        raise RuntimeError('The image composition worker stopped.')
                    entry=self.request('/history/'+prompt_id,timeout=60).get(prompt_id,{})
                    status=entry.get('status',{})
                    if status.get('status_str')=='error':
                        raise RuntimeError('Character composition failed. See Qwen-Image/logs/engine.log.')
                    if status.get('completed'):
                        results=entry.get('outputs',{}).get('save',{}).get('opengym_images',[])
                        if len(results)!=1 or not isinstance(results[0],str) or len(results[0])>45_000_000:
                            raise RuntimeError('The composition worker returned no valid image.')
                        raw=base64.b64decode(results[0],validate=True)
                        if not raw.startswith(b'\x89PNG\r\n\x1a\n'):raise RuntimeError('Expected a PNG composition.')
                        return raw,{'model':'Qwen-Image-2.1','seed':int(seed),'steps':int(steps),
                            'resolution':int(resolution),'prompt':prompt,'reference_count':len(images)-1}
                    time.sleep(.75)
                self.cancel();raise RuntimeError('Character composition exceeded one hour.')
            except Exception:
                if private:raise RuntimeError('Die geschützte Figurenkomposition wurde gestoppt oder ist fehlgeschlagen.') from None
                raise
            finally:
                try:self.request('/history',{'delete':[prompt_id]})
                except (OSError,RuntimeError):pass
