"""A disposable audio process, isolated from the image/chat Python runtimes."""
import atexit
import json
import os
import queue
import subprocess
import threading
import uuid
from pathlib import Path
from app.model_files import installation_manifest

ROOT = Path(__file__).resolve().parents[2]


class AudioEngine:
    def __init__(self, spec):
        self.spec = spec
        self.settings = spec["settings"]
        self.package = ROOT / self.settings["package"]
        self.weights = ROOT / self.settings["weights"]
        self.process = self.job = None
        atexit.register(self.unload)

    def installed(self):
        return ((self.package / "runtime-ready.json").is_file()
                and installation_manifest(self.weights).is_file())

    def generate(self, request, context):
        from llm_engine import ProcessJob
        if not self.installed():
            raise RuntimeError("Dieses Audiomodell wird noch installiert. Fortschritt im Audio-Tab.")
        directory = ROOT / "inference" / "Audio" / "cache" / "requests"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / (uuid.uuid4().hex + ".json")
        path.write_text(json.dumps({"provider": self.spec, "parameters": request}, ensure_ascii=False), encoding="utf-8")
        env = os.environ.copy()
        env.update(PYTHONNOUSERSITE="1", PYTHONUTF8="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                   HF_HOME=str(self.package / "cache" / "huggingface"),
                   CUDA_CACHE_PATH=str(self.package / "cache" / "cuda"),
                   TEMP=str(self.package / "cache"), TMP=str(self.package / "cache"),
                   ACESTEP_CHECKPOINTS_DIR=str(self.weights), TOKENIZERS_PARALLELISM="false")
        # Inference is local and never inherits download credentials or external proxies.
        for key in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
            env.pop(key, None)
        for folder in (self.package / "cache", self.package / "logs"):
            folder.mkdir(parents=True, exist_ok=True)
        logfile = self.package / "logs" / (self.spec["id"] + "-worker.log")
        result = None
        try:
            context.report(.01, desc="Audiomodell wird geladen …")
            self.process = subprocess.Popen([str(self.package / "runtime" / "python.exe"), "-s", "-u",
                str(ROOT / "app" / "models" / "workers" / "audio.py"), str(path)], cwd=ROOT, env=env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            self.job = ProcessJob(self.process)
            events = queue.Queue()
            process = self.process

            def read():
                for line in process.stdout:
                    events.put(line)
                events.put(None)
            threading.Thread(target=read, daemon=True).start()
            with logfile.open("w", encoding="utf-8") as log:
                while True:
                    context.check()
                    try:
                        line = events.get(timeout=.2)
                    except queue.Empty:
                        continue
                    if line is None:
                        break
                    log.write(line)
                    log.flush()
                    if "OPENGYM_EVENT " in line:
                        event, _ = json.JSONDecoder().raw_decode(line.split("OPENGYM_EVENT ", 1)[1])
                        context.report(event["progress"], desc=event["description"])
                    elif "OPENGYM_RESULT " in line:
                        result, _ = json.JSONDecoder().raw_decode(line.split("OPENGYM_RESULT ", 1)[1])
            if self.process.wait(timeout=10) or not result:
                raise RuntimeError(f"Audioerzeugung fehlgeschlagen. Details: {logfile.relative_to(ROOT)}")
            context.check()
            return result
        finally:
            self.unload()
            path.unlink(missing_ok=True)

    def unload(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        if self.job:
            self.job.close()
        self.process = self.job = None
