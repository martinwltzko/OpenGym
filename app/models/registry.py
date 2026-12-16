"""Capability bindings shared by the UI, jobs and model adapters.

Only adapter factories know concrete engines. Configuration uses paths relative to
OpenWeights, so moving the whole installation keeps it usable.
"""
import copy
import importlib
import json
import threading
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class ModelRegistry:
    def __init__(self, path=None):
        self.path = Path(path or ROOT / "data" / "models.json")
        if path is None and not self.path.is_file():
            self.path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / "config" / "models.default.json", self.path)
        self.lock = threading.RLock()
        self.engines = {}
        self.optional = json.loads((ROOT / "config/models.optional.json").read_text(encoding="utf-8"))["providers"]
        self.config = json.loads(self.path.read_text(encoding="utf-8"))
        if path is None:
            baseline = json.loads((ROOT / "config/models.default.json").read_text(encoding="utf-8"))
            changed = False
            for key, value in baseline['providers'].items():
                if (value.get('adapter') in ('app.models.adapters:resident_text','app.models.adapters:colibri') or key == 'nemo-chat') and key not in self.config['providers']:
                    self.config['providers'][key] = value
                    changed = True
            identity = baseline["defaults"].get("orchestration")
            if identity and 'orchestration' not in self.config['defaults']:
                self.config["defaults"]["orchestration"] = identity
                changed = True
            if changed:
                self._validate(self.config)
                temporary = self.path.with_suffix('.tmp')
                temporary.write_text(json.dumps(self.config,ensure_ascii=False,indent=2),encoding='utf-8')
                temporary.replace(self.path)
        self._validate(self.config)

    @staticmethod
    def _validate(config):
        for role, identity in config["defaults"].items():
            if role not in config["providers"][identity]["capabilities"]:
                raise ValueError(f"Provider {identity} does not support {role}.")
        for spec in config["providers"].values():
            allowed = {"app.models.adapters:"+name for name in ("moss", "qwen_image", "llama_cpp", "resident_text", "colibri", "qwen_tts", "audio")}
            if spec["adapter"] not in allowed or spec.get("transport", "local") != "local":
                raise ValueError("OpenGym erlaubt ausschließlich lokale Open-Weights-Modelladapter.")
            if any(key in spec.get("settings", {}) for key in ("base_url", "api_url", "endpoint", "api_key", "token")):
                raise ValueError("Online-Inferenz und API-Schlüssel sind in Modellkonfigurationen nicht erlaubt.")

    def spec(self, role=None, identity=None):
        with self.lock:
            identity = identity or self.config["defaults"][role]
            if identity in self.optional and identity not in self.config["providers"]:
                raise ValueError("Dieses Modell ist ausgeschaltet. Unter Einstellungen → Modelle lassen sich unzensierte Modelle nach einem Sicherheitshinweis einschalten.")
            spec = copy.deepcopy(self.config["providers"][identity])
            if role and role not in spec["capabilities"]:
                raise ValueError("Dieses Modell unterstützt den gewählten Modus nicht.")
            spec["id"] = identity
            return spec

    def engine(self, role=None, identity=None):
        with self.lock:
            spec = self.spec(role, identity)
            identity = spec["id"]
            if identity not in self.engines:
                module, factory = spec["adapter"].split(":")
                self.engines[identity] = getattr(importlib.import_module(module), factory)(spec)
            return self.engines[identity]

    def binding(self, role):
        return ModelBinding(self, role)

    def unload(self, except_ids=(), force=False):
        with self.lock:
            for identity, engine in self.engines.items():
                if identity not in except_ids:
                    if not force and hasattr(engine, 'release_transient'):
                        engine.release_transient()
                    else:
                        engine.unload()

    def reload(self):
        """Call under the job admission lock, while idle."""
        candidate = json.loads(self.path.read_text(encoding="utf-8"))
        self._validate(candidate)
        with self.lock:
            self.unload(force=True)
            self.engines.clear()
            self.config = candidate
        return self.snapshot()

    def select(self, role, identity):
        self.spec(role, identity)
        with self.lock:
            candidate = copy.deepcopy(self.config)
            candidate["defaults"][role] = identity
            self._validate(candidate)
            self.unload(force=role == 'orchestration')
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(candidate, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(self.path)
            self.config = candidate
        return self.snapshot()

    def add(self, identity, spec):
        with self.lock:
            if identity in self.config["providers"]:
                raise ValueError("Diese Modell-ID ist bereits vorhanden.")
            candidate = copy.deepcopy(self.config)
            candidate["providers"][identity] = spec
            self._validate(candidate)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(candidate, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(self.path)
            self.config = candidate
        return self.snapshot()

    def offer_optional(self, enabled):
        """Add or drop the opt-in providers; without them no feature can reach these models."""
        with self.lock:
            candidate = copy.deepcopy(self.config)
            for identity, spec in self.optional.items():
                if enabled:
                    candidate["providers"].setdefault(identity, copy.deepcopy(spec))
                elif candidate["providers"].pop(identity, None) and identity in self.engines:
                    self.engines.pop(identity).unload()
            standard = json.loads((ROOT / "config/models.default.json").read_text(encoding="utf-8"))["defaults"]
            for role, identity in candidate["defaults"].items():
                if identity not in candidate["providers"]:
                    candidate["defaults"][role] = standard[role]
            self._validate(candidate)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(candidate, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(self.path)
            self.config = candidate

    def remove(self, identity):
        with self.lock:
            if identity in self.config["defaults"].values():
                raise ValueError("Bitte zuerst ein anderes Standardmodell auswählen.")
            if not self.config["providers"].get(identity, {}).get("custom"):
                raise ValueError("Mitgelieferte Modelle bleiben im Katalog erhalten.")
            engine = self.engines.pop(identity, None)
            if engine: engine.unload()
            candidate = copy.deepcopy(self.config)
            candidate["providers"].pop(identity)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(candidate, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(self.path)
            self.config = candidate
        return self.snapshot()

    def snapshot(self):
        from app.models.context import context_limits
        with self.lock:
            providers = []
            for key, value in self.config["providers"].items():
                try:
                    installed = bool(self.engine(identity=key).installed())
                except (OSError, ValueError, KeyError, RuntimeError):
                    installed = False
                providers.append({"id": key, "label": value["label"], "capabilities": value["capabilities"],
                    "installed": installed, "custom": bool(value.get("custom")), "transport": "local",
                    "apps": value.get("apps"), "knowledge_cutoff": value.get("knowledge_cutoff"),
                    "resident": value.get("adapter") == 'app.models.adapters:resident_text',
                    **(context_limits(self.engines[key]) if key in self.engines and 'chat' in value['capabilities'] else {})})
                if value.get('adapter')=='app.models.adapters:colibri':
                    try:providers[-1]['colibri']=self.engine(identity=key).status()
                    except (OSError,ValueError,KeyError,RuntimeError):providers[-1]['colibri']={'installed':False,'error':'Colibri-Konfiguration prüfen.'}
            return {"defaults": copy.deepcopy(self.config["defaults"]), "providers": providers}


class ModelBinding:
    """Stable service reference; provider selection happens without UI changes."""
    def __init__(self, registry, role):
        self.registry, self.role = registry, role

    @property
    def spec(self):
        return self.registry.spec(self.role)

    def unload(self):
        engine = self.registry.engines.get(self.spec["id"])
        if engine:
            return engine.unload()

    def __getattr__(self, name):
        return getattr(self.registry.engine(self.role), name)
