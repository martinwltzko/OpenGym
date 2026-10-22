"""Provider-independent sound/music admission and output library."""
import json
import math
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class AudioService:
    def __init__(self, registry, jobs, release):
        self.registry, self.jobs, self.release = registry, jobs, release

    def models(self):
        result = self.registry.snapshot()
        result["providers"] = [dict(item, installed=self.registry.engine(identity=item["id"]).installed(),
            max_duration=self.registry.spec(identity=item["id"])["settings"]["max_duration"],
            family=self.registry.spec(identity=item["id"])["settings"]["family"])
            for item in result["providers"] if set(item["capabilities"]) & {"music", "sound_effects"}]
        try:
            result["installation"] = json.loads((ROOT / "inference/Audio" / "logs" / "installation-state.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            result["installation"] = {"stage": "not_started"}
        try:
            result["transfer"] = json.loads((ROOT / "inference/MOSS" / "logs" / "transfer-status.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            result["transfer"] = {}
        return result

    def submit(self, data):
        role = data.get("mode", "sound_effects")
        if role not in ("sound_effects", "music"):
            raise ValueError("Wähle Soundeffekte oder Musik.")
        spec = self.registry.spec(role, data.get("model"))
        engine = self.registry.engine(identity=spec["id"])
        if not engine.installed():
            raise ValueError("Dieses Modell wird noch installiert.")
        prompt = str(data.get("prompt", "")).strip()
        if not 1 <= len(prompt) <= 3000:
            raise ValueError("Bitte eine Beschreibung mit höchstens 3000 Zeichen eingeben.")
        duration = float(data.get("duration", 10))
        if not math.isfinite(duration) or not 1 <= duration <= spec["settings"]["max_duration"]:
            raise ValueError(f"Dauer: 1–{spec['settings']['max_duration']} Sekunden.")
        seed = secrets.randbelow(2**32) if data.get("randomize", True) else int(data.get("seed", 42))
        if not 0 <= seed < 2**32:
            raise ValueError("Seed muss zwischen 0 und 4294967295 liegen.")
        bpm = int(data.get("bpm", 120))
        if not 30 <= bpm <= 300:
            raise ValueError("Tempo: 30–300 BPM.")
        request = {"mode": role, "prompt": prompt, "duration": duration, "seed": seed,
            "steps": int(spec["settings"].get("steps", 8)), "bpm": bpm,
            "lyrics": str(data.get("lyrics", ""))[:4000], "instrumental": bool(data.get("instrumental", True)),
            "language": str(data.get("language", "en"))[:16], "planner": bool(data.get("planner", False))}

        def work(context):
            self.release()
            result = engine.generate(request, context)
            context.publish(spec["label"], [], result["files"], "Audio gespeichert.", seed)
        return self.jobs.submit(spec["label"], prompt, seed, work, engine.unload, kind="sound")

    def clips(self):
        items = []
        for model in ("Stable-Audio", "ACE-Step"):
            directory = ROOT / "outputs" / model
            for path in directory.glob("*.wav"):
                try:
                    from app.privacy import get_vault
                    meta = get_vault(ROOT).json(path.with_suffix('.meta'))
                    items.append({"model": meta["provider"]["label"], "provider": meta["provider"]["id"],
                        "file": str(path), "meta": str(path.with_suffix(".meta")), "name": path.name,
                        "prompt": meta["parameters"]["prompt"], "duration": meta["duration"],
                        "mode": meta["parameters"].get("mode", "music"),
                        "created_at": path.stat().st_mtime, "seed": meta["parameters"]["seed"]})
                except (OSError, ValueError, KeyError):
                    continue
        return sorted(items, key=lambda item:item["created_at"], reverse=True)
