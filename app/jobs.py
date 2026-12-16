"""One server-owned generation, independent of browser connections."""
import copy
import html
import json
import logging
import threading
import time
import uuid
from collections import OrderedDict
from pathlib import Path


class BusyError(RuntimeError):
    pass


class JobCancelled(RuntimeError):
    pass


class JobContext:
    def __init__(self, jobs, job_id, cancelled):
        self.jobs, self.job_id, self.cancelled = jobs, job_id, cancelled

    def check(self):
        if self.cancelled.is_set():
            raise JobCancelled("Generation cancelled.")

    def report(self, value=0, desc="Working…", **_):
        self.check()
        if isinstance(value, (tuple, list)):
            value = value[0] / max(1, value[1])
        self.jobs._progress(self.job_id, float(value), desc)

    def publish(self, model, images, files, message, seed):
        self.check()
        self.jobs._publish(self.job_id, model, images, files, message, seed)

    def preview(self, path, step, total):
        self.check()
        self.jobs._preview(self.job_id, path, step, total)

    def item(self, identity, **changes):
        self.check()
        with self.jobs.lock:
            if self.jobs.state['id']!=self.job_id:return
            row=next((row for row in self.jobs.state.get('items',[]) if row['id']==identity),None)
            if row is not None:
                row.update(changes)
                self.jobs._save()


class StudioJobs:
    def __init__(self, state_file):
        self.state_file = Path(state_file)
        self.lock = threading.RLock()
        self.cancelled = threading.Event()
        self.thread = None
        self.waiting = []
        self.queued_cancellations = {}
        self.energy = None
        self.preview_frames = OrderedDict()
        self.state = {"id": None, "active": False, "phase": "idle", "model": None,
                      "description": "Ready when you are.", "progress": 0, "started_at": None,
                      "finished_at": None, "seed": None, "prompt": "", "results": {}, "preview": None,
                      "queue": [], "items": [], "memory_released": True}
        try:
            self.state.update(json.loads(self.state_file.read_text(encoding="utf-8")))
            self.state["preview"] = None  # Sampling previews belong to the current server run.
            self.state["queue"] = []  # Work callbacks cannot survive a server restart.
            self.state["memory_released"] = True
            if self.state["active"]:
                for item in self.state.get('items',[]):
                    if item.get('status') in ('queued','running'):item['status']='interrupted'
                self.state.update(active=False, phase="interrupted", finished_at=time.time(),
                                  description="The previous generation stopped when the studio closed.")
                self._save()
        except (OSError, ValueError, TypeError):
            pass

    def _save(self):
        try:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.state_file.with_suffix(".tmp")
            temporary.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")
            for attempt in range(4):
                try:
                    temporary.replace(self.state_file)
                    break
                except PermissionError:
                    if attempt == 3:
                        raise
                    time.sleep(0.025 * (attempt + 1))
        except OSError:
            logging.exception("Could not save generation state")

    def snapshot(self):
        with self.lock:
            state = copy.deepcopy(self.state)
        end = time.time() if state["active"] else state["finished_at"]
        state["elapsed_seconds"] = round(max(0, (end or 0) - (state["started_at"] or end or 0)), 1)
        return state

    def start(self, model, prompt, seed, work, cleanup, kind="image", _job_id=None, items=None):
        with self.lock:
            if self.state["active"]:
                raise BusyError("Another request is already running. Wait for it to finish or stop it from any device.")
            job_id = _job_id or uuid.uuid4().hex
            self.cancelled = threading.Event()
            self.state.update(id=job_id, active=True, phase="running", model=model, prompt=prompt,
                              kind=kind,
                              memory_released=False,
                              seed=int(seed), progress=0, description=f"Starting {model}…",
                              started_at=time.time(), finished_at=None, preview=None, items=copy.deepcopy(items or []))
            self._save()
            self._energy_event('start_job', self.state)
            context = JobContext(self, job_id, self.cancelled)
            self.thread = threading.Thread(target=self._run, args=(context, work, cleanup), daemon=True,
                                           name=f"studio-{model}-{job_id[:8]}")
            self.thread.start()
            return self.snapshot()

    def _energy_event(self, method, *args):
        if self.energy is not None:
            try:
                getattr(self.energy, method)(*args)
            except Exception:
                # Accounting failures must never fail or block model jobs.
                logging.exception('Could not record inference energy lifecycle')

    def enable_idle_release(self, action, timeout=60, interval=1):
        def watch():
            while True:
                time.sleep(interval)
                with self.lock:
                    if self.state["active"] or self.waiting or self.state["memory_released"]:
                        continue
                    if time.time() - (self.state["finished_at"] or time.time()) < timeout:
                        continue
                    try:
                        action()
                        self.state["memory_released"] = True
                        self._save()
                    except Exception:
                        logging.exception("Could not release idle model workers; will retry")
        threading.Thread(target=watch, daemon=True, name="idle-model-release").start()

    def release_now(self, action):
        def release():
            action()
            self.state["memory_released"] = True
            self._save()
            return self.snapshot()
        return self.when_idle(release)

    def submit(self, model, prompt, seed, work, cleanup, kind="image", items=None, on_cancel=None):
        """Accept immutable image settings now; consume GPU memory only when the job runs."""
        with self.lock:
            if not self.state["active"]:
                return self.start(model, prompt, seed, work, cleanup, kind=kind, items=items)
            if self.state["phase"] == "failed":
                raise BusyError("Worker cleanup failed. Restart OpenGym before adding more jobs.")
            if len(self.waiting) >= 20:
                raise BusyError("The image queue is full (20 waiting jobs). Remove an item or try again later.")
            entry = {"id": uuid.uuid4().hex, "model": model, "prompt": prompt,
                     "seed": int(seed), "queued_at": time.time(), "kind": kind, "items":copy.deepcopy(items or [])}
            if on_cancel:self.queued_cancellations[entry['id']]=on_cancel
            self.waiting.append((entry, work, cleanup))
            self.state["queue"].append(entry)
            self._save()
            result = self.snapshot()
            result["submission"] = {"id": entry["id"], "phase": "queued", "position": len(self.waiting)}
            return result

    def _advance(self):
        # Called under the admission lock, after completion or successful worker cleanup.
        if self.waiting and not self.state["active"]:
            entry, work, cleanup = self.waiting.pop(0)
            self.queued_cancellations.pop(entry['id'],None)
            self.state["queue"].pop(0)
            self.start(entry["model"], entry["prompt"], entry["seed"], work, cleanup,
                       kind=entry.get("kind", "image"), _job_id=entry["id"],items=entry.get('items'))

    def _run(self, context, work, cleanup):
        phase = "completed"
        description = {"chat": "Antwort fertig.", "coding": "Coding-Auftrag abgeschlossen.",
                       "memory": "Erinnerungen gespeichert.",
                       "decision": "Colibri-Test abgeschlossen.",
                       "audio": "Sprachausgabe fertig. WAV und Metadaten wurden gespeichert.",
                       "sound": "Audio fertig. WAV und Metadaten wurden gespeichert."}.get(
                           self.state.get("kind"), "Generation complete. Images are saved in Recent images.")
        try:
            work(context)
            context.check()
            if getattr(context,'temporary',False):
                description='Temporäre Medien fertig. Nur im Arbeitsspeicher verfügbar.'
        except Exception as exc:
            if context.cancelled.is_set() or isinstance(exc, JobCancelled):
                phase, description = "cancelled", "Request stopped. Ready for another request."
            else:
                logging.exception("Server-owned generation failed")
                phase, description = "failed", str(exc)
        if phase == "completed":
            # Finish under the same lock used by cancel(), so an accepted cancellation cannot be lost.
            with self.lock:
                if not context.cancelled.is_set():
                    self.state.update(active=False, phase=phase, description=description,
                                      finished_at=time.time(), progress=1)
                    self._save()
                    self._energy_event('finish_job', context.job_id, phase)
                    self._advance()
                    return
            phase, description = "cancelled", "Request stopped. Ready for another request."
        cleanup_failed = False
        try:
            # Keep the slot occupied until GPU work has actually stopped.
            cleanup()
        except Exception:
            logging.exception("Could not release the model worker")
            cleanup_failed = True
            phase, description = "failed", "Worker cleanup failed. Restart the studio before generating again."
        with self.lock:
            for item in self.state.get('items',[]):
                if item.get('status') in ('queued','running'):item['status']='cancelled' if phase=='cancelled' else 'failed'
            self.state.update(active=cleanup_failed, phase=phase, description=description, finished_at=time.time())
            self._save()
            self._energy_event('finish_job', context.job_id, phase)
            self._advance()

    def cancel(self, expected_id=None):
        with self.lock:
            for index, (entry, _, _) in enumerate(self.waiting):
                if expected_id == entry["id"]:
                    self.waiting.pop(index)
                    self.state["queue"].pop(index)
                    callback=self.queued_cancellations.pop(entry['id'],None)
                    if callback:callback()
                    self._save()
                    return self.snapshot()
            if self.state["active"] and self.state["phase"] != "failed" and (not expected_id or expected_id == self.state["id"]):
                self.cancelled.set()
                self.state.update(phase="cancelling", description="Stopping generation and releasing its worker…")
                self._save()
            return self.snapshot()

    def when_idle(self, action):
        with self.lock:
            if self.state["active"]:
                raise BusyError("Another request is already running. Wait for it to finish or stop it from any device.")
            return action()

    def clear_completed(self, expected_id):
        """Clear the shared finished display, preserving files and the idle-release timer."""
        with self.lock:
            if self.state["active"] or self.waiting:
                raise BusyError("Während eines laufenden Auftrags kann die Anzeige nicht geleert werden.")
            if self.state["id"] != expected_id:
                raise ValueError("Die Warteschlange hat sich geändert. Bitte erneut versuchen.")
            self.state.update(id=None, phase="idle", model=None, kind=None, prompt="", seed=None,
                              progress=0, started_at=None, results={}, preview=None,
                              description="Bereit. Kein aktiver Auftrag.",items=[])
            self._save()
            return self.snapshot()

    def _progress(self, job_id, value, description):
        with self.lock:
            if self.state["id"] == job_id and self.state["phase"] == "running":
                self.state["progress"] = max(self.state["progress"], min(1, max(0, value)))
                self.state["description"] = description

    def _publish(self, job_id, model, images, files, message, seed):
        with self.lock:
            if self.state["id"] == job_id:
                self.state["results"][model] = {"revision": uuid.uuid4().hex, "images": list(images),
                    "files": list(files), "message": message, "seed": int(seed)}
                self._save()

    def _preview(self, job_id, path, step, total):
        with self.lock:
            if self.state["id"] == job_id and self.state["phase"] == "running":
                frame={"revision": f"{job_id}:{uuid.uuid4().hex}:{step}", "image_path": str(path),
                       "step": int(step), "total": int(total)}
                self.state['preview']=frame
                self.preview_frames[frame['revision']]=dict(frame,job_id=job_id)
                while len(self.preview_frames)>64:self.preview_frames.popitem(last=False)

    def preview_frame(self, revision=None):
        """Resolve the exact advertised frame, never a newer image with the same step."""
        with self.lock:
            if revision in self.preview_frames:return copy.deepcopy(self.preview_frames[revision])
            current=self.state.get('preview')
            if current and (revision is None or current['revision']==revision):
                return dict(current,job_id=self.state['id'])
            return None


def status_text(state):
    if not state["id"]:
        return state["description"]
    if state.get("kind") == "chat":
        return f"{state['model']} · {state['description']} · {state['elapsed_seconds']:.0f}s"
    percent = round(state["progress"] * 100)
    return f"{state['model']} · {percent}% · {state['description']} · {state['elapsed_seconds']:.0f}s · seed {state['seed']}"


def status_html(state):
    percent = round(state["progress"] * 100)
    title = {"running": "Generating", "cancelling": "Stopping", "completed": "Complete",
             "cancelled": "Cancelled", "failed": "Generation failed", "interrupted": "Interrupted", "idle": "Ready"}[state["phase"]]
    details = html.escape(status_text(state))
    prompt = html.escape(state.get("prompt", "")[:240])
    if not state["active"] and state["phase"] in ("idle", "completed", "cancelled"):
        last = f"Last request: {html.escape(state['model'])}. " if state.get("model") else ""
        return (f'<section class="shared-job" aria-label="Shared generation status" aria-live="polite">'
                f'<strong>Ready · shared across all devices</strong>'
                f'<p>{last}Start a chat or create an image.</p></section>')
    progress_value = '' if state.get("kind") == "chat" and state["active"] else f'value="{percent}"'
    return (f'<section class="shared-job" aria-label="Shared generation status" aria-live="polite">'
            f'<strong>{title} · shared across all devices</strong><p>{details}</p>'
            f'<progress aria-label="Generation progress" max="100" {progress_value}></progress>'
            f'<small>{prompt}</small></section>')
