"""Adapter for the copied TTS environment; shares OpenGym's single job slot."""
import atexit
import json
import os
import queue
import subprocess
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class VoiceEngine:
    supports_private_voice = True
    supports_temporary_voice = True
    def __init__(self, model_paths=None):
        self.model_paths = {key: str((ROOT.parents[1] / value).resolve()) for key, value in (model_paths or {}).items()}
        self.process = self.job = None
        atexit.register(self.unload)

    def installed(self):
        return (ROOT / "runtime" / "python.exe").is_file() and all(
            (Path(self.model_paths.get(mode, ROOT.parents[1] / "models" / "Qwen3-TTS" / name)) / "model.safetensors").is_file()
            for mode, name in {"preset": "Qwen3-TTS-12Hz-1.7B-CustomVoice",
                "design": "Qwen3-TTS-12Hz-1.7B-VoiceDesign", "clone": "Qwen3-TTS-12Hz-1.7B-Base"}.items())

    def generate(self, data, context):
        from llm_engine import ProcessJob
        if not self.installed():
            raise RuntimeError("Die lokale TTS-Umgebung wird noch kopiert.")
        request = dict(data, id=uuid.uuid4().hex, model_paths=self.model_paths)
        directory = ROOT / "cache" / "requests"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / (request["id"] + ".json")
        from app.privacy import get_vault
        owner=request.get('owner');private=bool(request.get('temporary') is True or (owner and get_vault(ROOT.parents[1]).protected(owner['scope'])))
        encoded=json.dumps(request,ensure_ascii=False)
        if not private:path.write_text(encoded,encoding='utf-8')
        env = os.environ.copy()
        env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONNOUSERSITE="1", PYTHONUTF8="1",
                   HF_HOME=str(ROOT/"cache"/"huggingface"), CUDA_CACHE_PATH=str(ROOT/"cache"/"cuda"),
                   TEMP=str(ROOT/"cache"), TMP=str(ROOT/"cache"))
        env["PATH"] = str(ROOT/"tools"/"sox") + os.pathsep + env.get("PATH", "")
        self.process = subprocess.Popen([str(ROOT/"runtime"/"python.exe"), "-s", "-u", str(ROOT/"worker.py"), "-" if private else str(path)],
            cwd=ROOT, env=env, stdin=subprocess.PIPE if private else subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace", creationflags=subprocess.CREATE_NO_WINDOW)
        if private:
            try:self.process.stdin.write(encoded);self.process.stdin.close()
            except BaseException:self.unload();raise
        self.job = ProcessJob(self.process)
        events = queue.Queue()
        process = self.process
        def read():
            for line in process.stdout:
                events.put(line)
            events.put(None)
        threading.Thread(target=read, daemon=True).start()
        result = None
        (ROOT/"logs").mkdir(parents=True,exist_ok=True)
        try:
            with (ROOT/"logs"/"worker.log").open("w", encoding="utf-8") as log:
                while True:
                    context.check()
                    try:
                        line = events.get(timeout=.2)
                    except queue.Empty:
                        continue
                    if line is None:
                        break
                    log.write('Private TTS worker event\n' if private else line)
                    log.flush()
                    if line.startswith("OPENGYM_EVENT "):
                        event = json.loads(line[14:])
                        context.report(event["progress"], desc=event["description"])
                    elif line.startswith("OPENGYM_RESULT "):
                        result = json.loads(line[15:])
                    elif line.startswith('OPENGYM_CLIP ') and hasattr(context,'clip'):
                        context.clip(json.loads(line[13:]))
                    elif line.startswith('OPENGYM_ITEM ') and hasattr(context,'item'):
                        item=json.loads(line[13:]);context.item(item.pop('id'),**item)
            if self.process.wait(timeout=10) or not result:
                raise RuntimeError("Sprachausgabe fehlgeschlagen. Details stehen unter inference/TTS/logs/worker.log.")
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
