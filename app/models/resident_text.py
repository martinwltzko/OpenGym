"""A small CPU model stays warm; foreground chat can borrow a GPU context."""
import time
import hashlib
from pathlib import Path

import psutil


class LocalContext:
    def __init__(self, timeout=90):
        self.deadline = time.monotonic() + timeout

    def check(self):
        if time.monotonic() > self.deadline:
            raise TimeoutError("Das Hilfsmodell hat das Zeitlimit überschritten.")

    def report(self, *args, **kwargs):
        self.check()


class ResidentTextEngine:
    supports_coding = False

    def __init__(self, manifest_path="inference/LLM/fast-text-manifest.json", settings=None):
        from llm_engine import LlmEngine
        options = settings or {}
        # Separately added resident models must not share an owned worker's port.
        key = str(Path(manifest_path).resolve()).casefold()
        port = 8191 if Path(manifest_path).name == 'fast-text-manifest.json' else 20000 + 2 * (int(hashlib.sha256(key.encode()).hexdigest()[:4],16) % 10000)
        common = {"context_size":4096,"threads":4,"batch_size":256,"micro_batch_size":128,
                  "sampling":{"top_k":50,"top_p":1.0,"presence_penalty":0.0,"repeat_penalty":1.05}}
        self.cpu = LlmEngine(manifest_path, {**common,"gpu_layers":0,"port":port,"background":True,**options.get("cpu",{})})
        self.gpu = LlmEngine(manifest_path, {**common,"context_size":8192,"gpu_layers":99,"port":port+1,**options.get("gpu",{})})
        self.model_name, self.model_label = self.cpu.model_name, self.cpu.model_label
        self.knowledge_cutoff = self.cpu.knowledge_cutoff

    def installed(self):
        return self.cpu.installed()

    def download_status(self):
        return "Hilfsmodell noch nicht installiert. Einstellungen → Modelle → LFM2.5."

    def warm(self):
        with self.cpu.lock:
            self.cpu.ensure(LocalContext())

    def generate_title(self, messages):
        result = []
        metrics = self.cpu.generate(messages, 64, .1, LocalContext(40),
            lambda text, state: result.append(text) if state["status"] == "complete" else None)
        return result[-1], metrics

    def generate_background(self, messages, max_tokens, context, update, response_format=None):
        """Bounded plugin instructions and memory tasks share the warm CPU context."""
        return self.cpu.generate(messages, max_tokens, .1, context, update, response_format=response_format)

    def release_background(self):
        return self.cpu.unload()

    def generate(self, messages, max_tokens, temperature, context, update):
        return self.gpu.generate(messages, max_tokens, temperature, context, update)

    def release_transient(self):
        """Normal model switches and idle cleanup preserve the CPU helper."""
        return self.gpu.unload()

    def unload(self):
        """Explicit release, configuration replacement and shutdown release both."""
        self.gpu.unload()
        self.cpu.unload()

    def resident_status(self):
        process = self.cpu.process
        loaded = bool(process and process.poll() is None)
        memory = 0
        if loaded:
            try:
                memory = psutil.Process(process.pid).memory_info().rss
            except (OSError, psutil.Error):
                pass
        return {"loaded":loaded,"ram_bytes":memory,"device":"cpu","knowledge_cutoff":self.knowledge_cutoff}
