"""A persistent private MOSS process that can be stopped without stopping the UI."""
import atexit
import json
import os
import queue
import subprocess
import sys
import threading
import uuid
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MARKER = "MOSS_EVENT "


class MossEngine:
    def __init__(self):
        self.lock = threading.RLock()
        self.process = None
        self.events = None
        self.log = None
        atexit.register(self.unload)

    def _start(self):
        if self.process and self.process.poll() is None:
            return
        self.unload()
        self.events = queue.Queue()
        events = self.events
        self.log = (ROOT / "logs" / "moss-engine.log").open("a", encoding="utf-8")
        self.process = subprocess.Popen([sys.executable, "-s", "-u", str(ROOT / "moss_worker.py"), str(os.getpid())],
            cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log,
            text=True, encoding="utf-8", bufsize=1,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        process = self.process

        def read():
            try:
                for line in process.stdout:
                    if line.startswith(MARKER):
                        events.put(json.loads(line[len(MARKER):]))
            finally:
                events.put({"type": "closed"})

        threading.Thread(target=read, daemon=True).start()

    def generate(self, model, config, progress, preview=None, owner=None, staged=False, temporary=False):
        with self.lock:
            self._start()
            request_id = uuid.uuid4().hex
            if owner:
                from app.chat_assets import ChatAssets
                owner=ChatAssets.owner(owner['scope'],owner['token']);request_id=owner['token']
            try:
                self.process.stdin.write(json.dumps({"id": request_id, "model": model, "config": asdict(config),'owner':owner,'staged':staged,'temporary':temporary}) + "\n")
                self.process.stdin.flush()
                last_value, last_description = 0, "Loading model"
                while True:
                    # This also checks cancellation while imports or model loading are blocking in the child.
                    progress(last_value, desc=last_description)
                    try:
                        event = self.events.get(timeout=0.2)
                    except queue.Empty:
                        continue
                    if event["type"] == "closed":
                        raise RuntimeError("The MOSS worker stopped. See MOSS/logs/moss-engine.log.")
                    if event.get("id") != request_id:
                        continue
                    if event["type"] == "progress":
                        last_value, last_description = event["value"], event["description"]
                    elif event["type"] == "preview" and preview is not None:
                        preview(event["path"], event["step"], event["total"])
                    elif event["type"] == "error":
                        raise RuntimeError(event["message"])
                    elif event["type"] == "result":
                        return event["images"], event["metadata"], event["message"]
            except BaseException:
                self.unload()
                raise

    def unload(self):
        with self.lock:
            if self.process:
                if self.process.poll() is None:
                    self.process.terminate()
                    try:
                        self.process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        self.process.kill()
                        self.process.wait(timeout=5)
                for stream in (self.process.stdin, self.process.stdout):
                    if stream:
                        stream.close()
                self.process = None
            if self.log:
                self.log.close()
                self.log = None
        return "MOSS released from memory."
