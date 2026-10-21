"""Audio views over the same flat outputs and shared SQLite media groups."""
import json
from app.paths import OUTPUTS


def snapshot(kind, group, audio, groups, media_url):
    if kind not in ("music", "sound", "speech"):
        raise ValueError("Unbekannter Spaces-Tab.")
    items = []
    if kind == "speech":
        for path in [*(OUTPUTS / "TTS").glob("*.wav"),*(OUTPUTS/'plugins').glob('*/*.wav')]:
            try:
                data = json.loads(path.with_suffix(".meta").read_text(encoding="utf-8"))
                if data.get("is_preview"): continue
                if data.get('schema') not in (None,'opengym.voice.v1'):continue
                items.append({"id": path.relative_to(OUTPUTS).as_posix(), "model": data.get("speaker") or "Stimme",
                    "prompt": data["text"], "duration": data["duration"], "created_at": path.stat().st_mtime,
                    "url": media_url(path), "meta_url": media_url(path.with_suffix(".meta"))})
            except (OSError, ValueError, KeyError): continue
    else:
        for clip in audio.clips():
            if clip["mode"] != ("sound_effects" if kind == "sound" else "music"): continue
            from pathlib import Path
            path = Path(clip["file"])
            items.append({key: clip[key] for key in ("model", "prompt", "duration", "created_at")} |
                {"id": path.parent.name+"/"+path.name, "url": media_url(path), "meta_url": media_url(path.with_suffix(".meta"))})
    by_id = {item["id"]: item for item in items}
    folders = [folder for folder in groups.snapshot() if any(member in by_id for member in folder["images"])]
    active = next((folder for folder in folders if folder["id"] == group), None)
    membership = {member: folder["id"] for folder in folders for member in folder["images"]}
    visible = [item for item in items if (membership.get(item["id"]) == active["id"] if active else item["id"] not in membership)]
    if not active:
        for folder in folders:
            members = [by_id[member] for member in folder["images"] if member in by_id]
            visible.append({"id": "group:"+folder["id"], "type": "group", "group_id": folder["id"],
                "name": folder["name"], "count": len(members),
                "created_at": max(folder["created_at"], max(item["created_at"] for item in members))})
    visible.sort(key=lambda item: item["created_at"], reverse=True)
    return {"items": visible, "total": len(items), "group": {"id":active["id"], "name":active["name"]} if active else None}
