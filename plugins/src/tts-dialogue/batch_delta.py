"""Match successful saved takes by their effective synthesis inputs."""

import hashlib
import json

from .pixelcrusher import safe_name


def audio_digest(path):
    import soundfile as sf
    if not path:
        return None
    try:
        samples, rate = sf.read(path, dtype="float32", always_2d=True)
        digest = hashlib.sha256(str(rate).encode())
        digest.update(samples.tobytes())
        return digest.hexdigest()
    except (OSError, RuntimeError):
        return None


def render_key(line, settings, language, direction, reference_digest=None):
    mode = settings["mode"]
    if mode == "clone" and not reference_digest:
        return None  # A missing reference cannot prove a matching voice.
    inputs = {
        "conversation": str(line["conversation_id"]), "entry": str(line["entry_id"]),
        "actor": line["actor"].strip().casefold(), "text": line["text"],
        "variable": bool(line.get("variant")), "language": language, "mode": mode,
        "speaker": settings.get("speaker", "Ryan") if mode == "preset" else None,
        "direction": direction if mode != "clone" else "",
        "reference": reference_digest if mode == "clone" else None,
        "reference_text": settings.get("reference_text", "") if mode == "clone" else None,
    }
    return hashlib.sha256(json.dumps(inputs, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def mark_reusable(plan, settings, language, references, origin_folder, direction_for):
    import soundfile as sf
    """Annotate takes to copy. Never trust option ordinals or output filenames."""
    current_digests = {actor: audio_digest(path) for actor, path in references.items()}
    candidates = {}
    seen = set()
    while origin_folder and origin_folder.resolve() not in seen:
        seen.add(origin_folder.resolve())
        try:
            previous = json.loads((origin_folder / "batch.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            previous = {}
        old_digests = {}
        for row in previous.get("results", []):
            if row.get("status") != "generated":
                continue
            source = (origin_folder / row["filename"]).resolve()
            if not source.is_relative_to(origin_folder.resolve()) or not source.is_file():
                continue
            try:
                sf.info(source)
            except (OSError, RuntimeError):
                continue
            key = row.get("render_key")
            if not key:
                old_settings = previous.get("actor_settings", {}).get(row["actor_id"])
                if not old_settings:
                    continue
                actor_id = row["actor_id"]
                if old_settings["mode"] == "clone" and actor_id not in old_digests:
                    reference = origin_folder / f"clone_{safe_name(row['actor'])}_{safe_name(actor_id)}.wav"
                    old_digests[actor_id] = audio_digest(reference)
                # Legacy manifests store the direction actually sent to Qwen.
                direction = row.get("direction")
                if direction is None:
                    continue
                key = render_key(row, old_settings, previous.get("language", "English"),
                                 direction, old_digests.get(actor_id))
            if key:
                # Prefer the most recent successful take in the batch lineage.
                candidates.setdefault(key, {"path": str(source), "batch_id": previous.get("id")})
        parent_id = previous.get("origin_batch_id") or ""
        if len(parent_id) == 12 and all(c in "0123456789abcdef" for c in parent_id):
            origin_folder = next((folder for folder in origin_folder.parent.glob(f"*_{parent_id}")
                                  if folder.is_dir()), None)
        else:
            origin_folder = None
    for line in plan["selected"]:
        voice = settings[line["actor_id"]]
        direction = direction_for(voice, line) if voice["mode"] != "clone" else ""
        key = render_key(line, voice, language, direction, current_digests.get(line["actor_id"]))
        line["render_key"] = key
        if key in candidates:
            line["reuse"] = candidates[key]
    plan["reused"] = sum("reuse" in line for line in plan["selected"])
    plan["to_generate"] = plan["total"] - plan["reused"]
