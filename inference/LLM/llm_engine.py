"""Portable llama.cpp, owned by OpenGym and reachable only on loopback."""
import atexit
import ctypes
import json
import os
import queue
import secrets
import subprocess
import threading
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
MANIFEST = json.loads((ROOT / "model-manifest.json").read_text(encoding="utf-8"))
MODEL_FILE = next(item for item in MANIFEST["files"] if item["name"].endswith(".gguf"))
MODEL = ROOT / MODEL_FILE["destination"]
MODEL_NAME = MANIFEST["model"]
MODEL_LABEL = MANIFEST.get("display_name", MODEL_NAME)
MODEL_QUANTIZATION = MANIFEST["quantization"]
MODEL_BYTES = MODEL_FILE["size"]
MODEL_SHA256 = MODEL_FILE["sha256"]


class ProcessJob:
    """Windows closes this handle on frontend exit, killing its owned native worker."""
    def __init__(self, process):
        self.handle = None
        if os.name != "nt":
            return
        from ctypes import wintypes as w

        class Basic(ctypes.Structure):
            _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64),
                        ("flags", w.DWORD), ("minimum", ctypes.c_size_t), ("maximum", ctypes.c_size_t),
                        ("active", w.DWORD), ("affinity", ctypes.c_size_t),
                        ("priority", w.DWORD), ("scheduling", w.DWORD)]

        class Io(ctypes.Structure):
            _fields_ = [(name, ctypes.c_uint64) for name in
                        ("reads", "writes", "other", "read_bytes", "write_bytes", "other_bytes")]

        class Extended(ctypes.Structure):
            _fields_ = [("basic", Basic), ("io", Io), ("process_memory", ctypes.c_size_t),
                        ("job_memory", ctypes.c_size_t), ("peak_process", ctypes.c_size_t),
                        ("peak_job", ctypes.c_size_t)]

        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
        self.kernel.CreateJobObjectW.restype = w.HANDLE
        self.kernel.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
        self.kernel.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
        self.kernel.CloseHandle.argtypes = [w.HANDLE]
        self.handle = self.kernel.CreateJobObjectW(None, None)
        info = Extended()
        info.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self.handle or not self.kernel.SetInformationJobObject(self.handle, 9, ctypes.byref(info), ctypes.sizeof(info)):
            self.close()
            raise ctypes.WinError(ctypes.get_last_error())
        if not self.kernel.AssignProcessToJobObject(self.handle, int(process._handle)):
            self.close()
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


class LlmEngine:
    def __init__(self, manifest_path=None, settings=None):
        manifest_file = Path(manifest_path) if manifest_path else ROOT / "model-manifest.json"
        if not manifest_file.is_absolute():
            manifest_file = ROOT.parents[1] / manifest_file
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        entry = next(item for item in manifest["files"] if item["name"].endswith(".gguf"))
        self.model_path = manifest_file.parent / entry["destination"]
        self.model_name = manifest["model"]
        self.model_label = manifest.get("display_name", self.model_name)
        self.model_bytes, self.model_sha256 = entry["size"], entry["sha256"]
        self.ready_file = manifest_file.parent / manifest.get("receipt", "installation-ready.json")
        self.knowledge_cutoff = manifest.get('knowledge_cutoff')
        self.model_quantization = manifest.get('quantization')
        self.lock = threading.RLock()
        self.process = self.job = self.log = None
        self.settings = json.loads((ROOT / "settings.json").read_text(encoding="utf-8"))
        self.settings.update(settings or {})
        self.supports_coding=self.settings.get('supports_coding',True)
        self.url = f"http://127.0.0.1:{self.settings['port']}"
        self.http = requests.Session()
        self.http.trust_env = False
        self.api_key = secrets.token_urlsafe(32)
        self.http.headers["Authorization"] = f"Bearer {self.api_key}"
        atexit.register(self.unload)

    def installed(self):
        try:
            ready = json.loads(self.ready_file.read_text(encoding="utf-8-sig"))
            return (ready["model_sha256"] == self.model_sha256 and self.model_path.stat().st_size == self.model_bytes
                    and (ROOT / "runtime" / "llama-server.exe").is_file())
        except (OSError, ValueError, KeyError):
            return False

    def download_status(self):
        MODEL, MODEL_BYTES = self.model_path, self.model_bytes
        if MODEL.is_file() and not self.installed():
            return "**Verifying the downloaded chat model…** Chat becomes available after the SHA-256 check."
        try:
            # NTFS directory listings can retain size zero until curl closes its handle.
            with (MODEL if MODEL.is_file() else MODEL.with_name(MODEL.name + ".part")).open("rb") as stream:
                received = stream.seek(0, 2)
        except OSError:
            received = 0
        return f"**Chat model downloading · {received/1e9:.1f} / {MODEL_BYTES/1e9:.1f} GB · {received/MODEL_BYTES:.0%}.** Maximum 8 MB/s. Image tools remain available."

    def ensure(self, context):
        if self.process and self.process.poll() is None:
            return
        self.unload()
        if not self.installed():
            raise RuntimeError("The chat model is still downloading. Use Settings > Models if installation was interrupted.")
        # Never attach to a pre-existing listener: it may belong to another application.
        import socket
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", int(self.settings["port"]))) == 0:
                raise RuntimeError(f"Chat port {self.settings['port']} is in use by another application.")
        env = os.environ.copy()
        for name, folder in {"LLAMA_CACHE": "cache/llama", "CUDA_CACHE_PATH": "cache/cuda",
                             "TEMP": "cache/temp", "TMP": "cache/temp"}.items():
            directory = ROOT / folder
            directory.mkdir(parents=True, exist_ok=True)
            env[name] = str(directory)
        env["HF_HUB_OFFLINE"] = "1"
        env["LLAMA_API_KEY"] = self.api_key
        if str(self.settings["gpu_layers"]) == "0":
            env["CUDA_VISIBLE_DEVICES"] = "-1"
        args = [str(ROOT / "runtime" / "llama-server.exe"), "--model", str(self.model_path),
                "--alias", self.model_name, "--host", "127.0.0.1", "--port", str(self.settings["port"]),
                "--ctx-size", str(self.settings["context_size"]), "--parallel", "1",
                "--n-gpu-layers", str(self.settings["gpu_layers"]),
                "--threads", str(self.settings["threads"]), "--threads-batch", str(self.settings["threads"]),
                "--batch-size", str(self.settings["batch_size"]), "--ubatch-size", str(self.settings["micro_batch_size"]),
                "--flash-attn", "on", "--cache-type-k", "q8_0", "--cache-type-v", "q8_0",
                "--jinja", "--chat-template-kwargs", '{"enable_thinking":false}',
                "--no-webui", "--offline", "--fit", "on", "--fit-target", "1536"]
        if self.settings.get('chat_template_file'):
            template = (ROOT.parents[1] / self.settings['chat_template_file']).resolve()
            if not template.is_file():
                raise ValueError('The configured chat template is missing.')
            args.extend(['--chat-template-file', str(template)])
        log_name = "engine" if self.settings['port'] == 8190 else f"engine-{self.settings['port']}"
        self.log = (ROOT / "logs" / f"{log_name}.log").open("w", encoding="utf-8")
        try:
            self.process = subprocess.Popen(args, cwd=ROOT, env=env, stdout=self.log, stderr=subprocess.STDOUT,
                creationflags=(subprocess.CREATE_NO_WINDOW | (subprocess.BELOW_NORMAL_PRIORITY_CLASS if self.settings.get("background") else 0)) if os.name == "nt" else 0)
            self.job = ProcessJob(self.process)
            worker_file = "worker.json" if self.settings['port'] == 8190 else f"worker-{self.settings['port']}.json"
            (ROOT / "logs" / worker_file).write_text(json.dumps({"pid": self.process.pid, "owner_pid": os.getpid(), "args": args}, indent=2), encoding="utf-8")
            deadline = time.monotonic() + 300
            while time.monotonic() < deadline:
                context.check()
                context.report(0.02, desc="Loading chat model into memory…")
                if self.process.poll() is not None:
                    raise RuntimeError("The chat model could not start. See LLM/logs/engine.log.")
                try:
                    if self.http.get(self.url + "/health", timeout=1).status_code == 200:
                        return
                except requests.RequestException:
                    pass
                time.sleep(0.3)
            raise RuntimeError("Chat model loading timed out. See LLM/logs/engine.log.")
        except BaseException:
            self.unload()
            raise

    def _fit_messages(self, messages, max_tokens, context):
        messages = list(messages)
        while True:
            context.check()
            template = self.http.post(self.url + "/apply-template", json={"messages": messages,
                "add_generation_prompt": True, "chat_template_kwargs": {"enable_thinking": False}}, timeout=15)
            template.raise_for_status()
            tokenized = self.http.post(self.url + "/tokenize", json={"content": template.json()["prompt"]}, timeout=15)
            tokenized.raise_for_status()
            if len(tokenized.json()["tokens"]) + max_tokens + 128 <= self.settings["context_size"]:
                return messages
            if len(messages) <= 2:
                raise ValueError("This message is too long for the chat context. Please shorten it.")
            # Keep the system instruction and most recent complete exchanges.
            del messages[1:3]

    def generate(self, messages, max_tokens, temperature, context, update, response_format=None):
        with self.lock:
            self.ensure(context)
            context.report(0.05, desc="Reading your conversation…")
            messages = self._fit_messages(messages, max_tokens, context)
            payload = {"model": self.model_name, "messages": messages, "stream": True,
                "stream_options": {"include_usage": True}, "max_tokens": max_tokens,
                "temperature": temperature, "top_p": 0.8, "top_k": 20, "min_p": 0.0,
                "presence_penalty": 1.5, "chat_template_kwargs": {"enable_thinking": False}}
            payload.update(self.settings.get("sampling", {}))
            if response_format is not None:
                payload["response_format"] = response_format
            events = queue.Queue()
            stopped = threading.Event()

            def receive():
                try:
                    with self.http.post(self.url + "/v1/chat/completions", json=payload,
                                        stream=True, timeout=(10, 300)) as response:
                        if response.status_code != 200:
                            raise RuntimeError(f"Chat request failed: {response.text[:500]}")
                        for line in response.iter_lines(chunk_size=1):
                            if stopped.is_set():
                                return
                            if not line.startswith(b"data: "):
                                continue
                            data = line[6:]
                            if data == b"[DONE]":
                                break
                            events.put(("data", json.loads(data)))
                    events.put(("done", None))
                except Exception as exc:
                    events.put(("error", exc))

            receiver = threading.Thread(target=receive, daemon=True, name="local-llm-stream")
            receiver.start()
            started, first, last_update = time.monotonic(), None, 0.0
            content, usage, timings, count = "", {}, {}, 0
            try:
                while True:
                    context.check()
                    try:
                        event, data = events.get(timeout=0.2)
                    except queue.Empty:
                        continue
                    if event == "error":
                        raise data
                    if event == "done":
                        break
                    if data.get("error"):
                        raise RuntimeError(str(data["error"]))
                    usage = data.get("usage") or usage
                    timings = data.get("timings") or timings
                    for choice in data.get("choices", []):
                        delta = choice.get("delta", {}).get("content") or ""
                        if delta:
                            first = first or time.monotonic()
                            content += delta
                            count += 1
                    if time.monotonic() - last_update >= 0.15:
                        update(content, {"status": "streaming"})
                        context.report(min(0.95, 0.1 + 0.85 * count / max_tokens), desc=f"Writing reply · {count} tokens")
                        last_update = time.monotonic()
                tokens = usage.get("completion_tokens", count)
                metrics = {"status": "complete", "tokens": tokens, "seconds": round(time.monotonic()-started, 2),
                    "prompt_tokens": usage.get("prompt_tokens"), "retained_messages": len(messages)-1,
                    "first_token_seconds": round(first-started, 2) if first else None,
                    "tokens_per_second": round(timings.get("predicted_per_second") or tokens/max(0.01, time.monotonic()-(first or started)), 2)}
                if not content.strip():
                    raise RuntimeError("The model returned an empty reply. Try sending the message again.")
                update(content, metrics)
                return metrics
            except BaseException:
                self.unload()
                raise
            finally:
                stopped.set()
                receiver.join(timeout=2)

    def unload(self):
        with self.lock:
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
            if self.log:
                self.log.close()
                self.log = None
            return "Chat model released from memory."
