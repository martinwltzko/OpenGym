"""Local OpenCode runner, using the same on-demand Qwen server and GPU admission slot."""
import atexit
import copy
import json
import os
import queue
import re
import subprocess
import threading
import time
import uuid
from pathlib import Path

from app.chat_store import ChatStore
from app.paths import PROJECT
from llm_engine import MODEL_NAME, ProcessJob

PACKAGE = PROJECT / "inference" / "OpenCode"
SKIP = {".git", "node_modules", ".venv", "venv", "__pycache__", ".opencode", "dist", "build"}
PROMPT = ("You are OpenGym's local coding agent. Answer in the user's language, briefly. "
          "Inspect relevant files and use tools to implement requested changes in the selected project. "
          "Use relative project paths. Do not access files outside the project. "
          "Do not install packages or download files; explain any missing dependency. "
          "Never claim a command or test ran unless you actually ran it. Keep changes focused.")


class CodingService:
    def __init__(self, jobs, chat, release_images):
        self.jobs, self.chat, self.release_images = jobs, chat, release_images
        self.store = ChatStore(PROJECT / "data" / "opengym.sqlite3")
        self.lock = threading.RLock()
        self.process = self.process_job = None
        self.active_project = None
        self.active_engine = None
        with self.store.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS coding_projects (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, path TEXT NOT NULL UNIQUE, session TEXT
                );
                CREATE TABLE IF NOT EXISTS coding_runs (
                    id TEXT PRIMARY KEY, project TEXT NOT NULL, created_at REAL NOT NULL, payload TEXT NOT NULL
                );
            """)
            for identity, payload in db.execute("SELECT id,payload FROM coding_runs"):
                record = json.loads(payload)
                if record["status"] in ("loading", "running"):
                    record["status"] = "interrupted"
                    db.execute("UPDATE coding_runs SET payload=? WHERE id=?", (json.dumps(record), identity))
        atexit.register(self.unload)

    def projects(self):
        with self.store.connect() as db:
            return [dict(zip(("id", "name", "path", "session"), row)) for row in db.execute(
                "SELECT id,name,path,session FROM coding_projects ORDER BY name")]

    def project(self, identity):
        project = next((p for p in self.projects() if p["id"] == identity), None)
        if not project or not Path(project["path"]).is_dir():
            raise ValueError("Wähle einen verfügbaren Projektordner.")
        return project

    def delete(self, identity):
        """Remove OpenGym's project/history records, never the source directory."""
        with self.jobs.lock, self.lock, self.store.connect() as db:
            if self.active_project == identity:
                raise ValueError("Bitte den laufenden Coding-Auftrag zuerst stoppen.")
            if not db.execute("SELECT 1 FROM coding_projects WHERE id=?", (identity,)).fetchone():
                raise ValueError("Dieses Projekt wurde bereits entfernt.")
            db.execute("DELETE FROM coding_runs WHERE project=?", (identity,))
            db.execute("DELETE FROM coding_projects WHERE id=?", (identity,))
        return {"deleted": True, "id": identity}

    def register(self, name, path=None):
        name = str(name or "").strip()
        if not name or len(name) > 80:
            raise ValueError("Bitte einen Projektnamen mit höchstens 80 Zeichen eingeben.")
        if path:
            folder = Path(str(path)).expanduser().resolve()
            if not folder.is_dir() or folder == Path(folder.anchor):
                raise ValueError("Der Projektordner muss bereits existieren.")
        else:
            slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", name).strip("-_") or "projekt"
            if slug.upper() in {"CON", "PRN", "AUX", "NUL", *["COM"+str(i) for i in range(10)], *["LPT"+str(i) for i in range(10)]}:
                raise ValueError("Bitte einen anderen Projektnamen wählen.")
            folder = PROJECT / "workspaces" / slug
            folder.mkdir(parents=True, exist_ok=True)
            folder = folder.resolve()
        with self.store.connect() as db:
            db.execute("INSERT OR IGNORE INTO coding_projects VALUES (?,?,?,NULL)",
                       (uuid.uuid4().hex, name, str(folder)))
        return next(p for p in self.projects() if p["path"] == str(folder))

    def snapshot(self, identity=None):
        from app.models.context import context_limits
        projects = self.projects()
        project = next((p for p in projects if p["id"] == identity), projects[0] if projects else None)
        runs = []
        if project:
            with self.store.connect() as db:
                runs = [json.loads(row[0]) for row in db.execute(
                    "SELECT payload FROM coding_runs WHERE project=? ORDER BY created_at DESC LIMIT 30", (project["id"],))][::-1]
        return {"installed": (PACKAGE / "runtime" / "opencode.exe").is_file(),
                "projects": projects, "current": project["id"] if project else None,
                "runs": runs, "model": self.chat.engine.model_name,**context_limits(self.active_engine or self.chat.engine)}

    def save(self, run):
        with self.lock, self.store.connect() as db:
            db.execute("INSERT INTO coding_runs VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
                (run["id"], run["project"], run["created_at"], json.dumps(run, ensure_ascii=False)))

    def environment(self, engine=None):
        engine = engine or self.chat.engine
        env = os.environ.copy()
        # XDG variables work on Windows too; leave the user's HOME variables alone.
        for variable, child in {"XDG_DATA_HOME": "data", "XDG_CACHE_HOME": "cache",
                "XDG_CONFIG_HOME": "config", "XDG_STATE_HOME": "state", "TEMP": "temp", "TMP": "temp",
                "OPENCODE_TEST_HOME": "home"}.items():
            folder = PACKAGE / child
            folder.mkdir(parents=True, exist_ok=True)
            env[variable] = str(folder)
        env.update(OPENCODE_DISABLE_AUTOUPDATE="1", OPENCODE_DISABLE_MODELS_FETCH="1",
            OPENCODE_DISABLE_PROJECT_CONFIG="1", OPENCODE_PURE="1", OPENCODE_EXPERIMENTAL_DISABLE_FILEWATCHER="1",
            OPENCODE_DISABLE_FFF="1", OPENCODE_DB=str(PACKAGE / "data" / "opencode.sqlite3"),
            OPENGYM_LLM_KEY=engine.api_key,
            OPENCODE_CONFIG=str(PACKAGE / "opencode.json"))
        return env

    def write_config(self, engine=None):
        engine = engine or self.chat.engine
        config = {"$schema": "https://opencode.ai/config.json", "autoupdate": False, "share": "disabled",
            "snapshot": False, "lsp": False, "formatter": False, "enabled_providers": ["opengym"],
            "model": "opengym/"+engine.model_name, "small_model": "opengym/"+engine.model_name, "default_agent": "opengym",
            "provider": {"opengym": {"npm": "@ai-sdk/openai-compatible", "name": "OpenGym · lokal",
                "options": {"baseURL": engine.url+"/v1", "apiKey": "{env:OPENGYM_LLM_KEY}", "timeout": 600000},
                "models": {engine.model_name: {"name": engine.model_name, "tool_call": True, "reasoning": False,
                    "limit": {"context": engine.settings["context_size"], "output": 2048}}}}},
            "permission": {"*": "allow", "external_directory": "deny", "task": "deny", "question": "deny",
                "webfetch": "deny", "websearch": "deny", "skill": "deny", "doom_loop": "deny"},
            "agent": {"opengym": {"mode": "primary", "prompt": PROMPT, "steps": 12,
                "temperature": 0.3}, "title": {"disable": True}},
            "compaction": {"auto": True, "prune": True}}
        bash = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git" / "bin" / "bash.exe"
        if bash.is_file():
            config["shell"] = str(bash)
        PACKAGE.mkdir(parents=True, exist_ok=True)
        (PACKAGE / "opencode.json").write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")

    def send(self, identity, message, fresh=False, model=None):
        engine = self.chat.resolve_engine(model)
        if getattr(engine, 'supports_coding', True) is False:
            raise ValueError('Dieses Hilfsmodell ist für Titel und kurze Chats gedacht. Bitte ein Coding-Modell wählen.')
        message = str(message or "").strip()
        if not message or len(message) > 16000:
            raise ValueError("Bitte einen Auftrag mit 1 bis 16.000 Zeichen eingeben.")
        project = self.project(identity)
        if not (PACKAGE / "runtime" / "opencode.exe").is_file():
            raise ValueError("OpenCode ist noch nicht installiert.")

        def admitted():
            project = self.project(identity)
            self.active_project = identity
            self.active_engine = engine
            run = {"id": uuid.uuid4().hex, "project": identity, "message": message,
                   "created_at": time.time(), "status": "loading", "events": [], "error": None,
                   "model": engine.model_name, "provider": model}
            self.save(run)

            def work(context):
                try:
                    if self.chat.prepare_engine:
                        self.chat.prepare_engine(engine)
                    else:
                        self.release_images()
                    context.check()
                    engine.ensure(context)
                    context.check()
                    self.write_config(engine)
                    args = [str(PACKAGE / "runtime" / "opencode.exe"), "run", "--format", "json",
                            "--agent", "opengym", "--title", "OpenGym Coding", "--dir", project["path"]]
                    if project["session"] and not fresh:
                        args.extend(["--session", project["session"]])
                    context.report(.05, desc="OpenCode arbeitet im Projekt …")
                    self.process = subprocess.Popen(args, cwd=project["path"], env=self.environment(engine),
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                    self.process_job = ProcessJob(self.process)
                    stream = queue.Queue()
                    def read():
                        for line in self.process.stdout:
                            stream.put(line.decode("utf-8", errors="replace"))
                        stream.put(None)
                    threading.Thread(target=read, daemon=True, name="opencode-events").start()
                    self.process.stdin.write(message.encode("utf-8"))
                    self.process.stdin.close()
                    run["status"] = "running"
                    self.save(run)
                    diagnostics = []
                    while True:
                        context.check()
                        try:
                            line = stream.get(timeout=.2)
                        except queue.Empty:
                            continue
                        if line is None:
                            break
                        try:
                            event = json.loads(line)
                        except ValueError:
                            diagnostics.append(line.strip())
                            continue
                        if not isinstance(event, dict):
                            continue
                        if event.get("sessionID"):
                            with self.store.connect() as db:
                                db.execute("UPDATE coding_projects SET session=? WHERE id=?", (event["sessionID"], identity))
                        if event.get("type") in ("text", "tool_use", "error", "step_start", "step_finish"):
                            # Keep bounded UI history; full agent sessions live in OpenCode's own local database.
                            run["events"].append(event)
                            run["events"] = run["events"][-150:]
                            self.save(run)
                        if event.get("type") == "error":
                            error = event.get("error", {})
                            raise RuntimeError(str(error.get("data", {}).get("message") or error.get("name") or "OpenCode-Fehler"))
                        if event.get("type") == "tool_use":
                            context.report(.2, desc="OpenCode · "+str(event.get("part", {}).get("tool", "Dateiaktion")))
                    code = self.process.wait(timeout=10)
                    if code or not any(e.get("type") in ("text", "tool_use") for e in run["events"]):
                        raise RuntimeError("OpenCode: "+" ".join(diagnostics[-4:])[:800])
                    run["status"] = "complete"
                except BaseException as exc:
                    run["status"] = "cancelled" if context.cancelled.is_set() else "failed"
                    run["error"] = str(exc).replace(engine.api_key, "[redacted]")
                    raise
                finally:
                    self.unload()
                    self.save(run)
                    self.active_project = None

            try:
                return self.jobs.start("OpenCode · " + engine.model_name, message, 0, work, self.cancel, kind="coding")
            except BaseException:
                self.active_project = None
                raise
        return self.jobs.when_idle(admitted)

    def unload(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        if self.process_job:
            self.process_job.close()
        self.process_job = self.process = None

    def cancel(self):
        self.unload()
        (self.active_engine or self.chat.engine).unload()

    def files(self, identity):
        base = Path(self.project(identity)["path"]).resolve()
        found = []
        for root, folders, names in os.walk(base, followlinks=False):
            folders[:] = [f for f in folders if f not in SKIP and not (Path(root)/f).is_symlink()]
            for name in names:
                path = Path(root)/name
                if not path.is_symlink() and path.resolve().is_relative_to(base):
                    found.append(path.relative_to(base).as_posix())
                if len(found) >= 2000:
                    return sorted(found)
        return sorted(found)

    def file(self, identity, name):
        base = Path(self.project(identity)["path"]).resolve()
        path = (base / str(name)).resolve()
        if not path.is_relative_to(base) or not path.is_file() or any(p in SKIP for p in path.relative_to(base).parts):
            raise ValueError("Datei nicht verfügbar.")
        if path.stat().st_size > 2*1024*1024:
            raise ValueError("Die Dateivorschau ist auf 2 MB begrenzt.")
        return path
