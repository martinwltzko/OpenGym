"""Audio views over the same flat outputs and shared SQLite media groups."""
import json
from app.paths import OUTPUTS


def snapshot(kind, group, audio, groups, media_url, *, thumbnails=None, contacts=None, speaker=None, privacy=None):
    if kind not in ("music", "sound", "speech"):
        raise ValueError("Unbekannter Spaces-Tab.")
    items = []
    if kind == "speech":
        for path in [*(OUTPUTS / "TTS").glob("*.wav"),*(OUTPUTS/'plugins').glob('*/*.wav')]:
            try:
                from app.privacy import get_vault
                data = get_vault(OUTPUTS.parent).json(path.with_suffix('.meta'))
                if data.get("is_preview"): continue
                if data.get('schema') not in (None,'opengym.voice.v1'):continue
                from app.thumbnails import voice_identity
                items.append({"id": path.relative_to(OUTPUTS).as_posix(), "model": data.get("speaker") or "Stimme",
                    "voice_contact": voice_identity(data), "speaker_name": data.get('profile_name') or data.get('contact_name') or data.get('speaker') or 'Ohne Stimmprofil',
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
    if thumbnails:
        thumbnails.decorate(items, contacts=contacts)
    speakers = {}
    if kind == 'speech':
        for item in items:
            identity = item.get('voice_contact') or 'unassigned'
            entry = speakers.setdefault(identity, {'id':identity, 'name':item['speaker_name'], 'avatar_url':item.get('speaker_avatar'), 'count':0})
            entry['count'] += 1
        if speaker:
            items = [item for item in items if (item.get('voice_contact') or 'unassigned') == speaker]
    by_id = {item["id"]: item for item in items}
    folders=groups.snapshot()
    if privacy:folders=[privacy.decorate(folder) for folder in folders]
    folders = [folder for folder in folders if any(member in by_id for member in folder['images']) or (folder.get('private') and folder.get('kind')==kind)]
    active = next((folder for folder in folders if folder["id"] == group), None)
    if active and active.get('locked'):
        from app.privacy.vault import Locked
        raise Locked()
    membership = {member: folder["id"] for folder in folders for member in folder["images"]}
    hidden={member for folder in folders if folder.get('locked') for member in folder['images']}
    visible = [item for item in items if item['id'] not in hidden and (membership.get(item["id"]) == active["id"] if active else item["id"] not in membership)]
    if not active:
        for folder in folders:
            members = [by_id[member] for member in folder["images"] if member in by_id]
            visible.append({"id": "group:"+folder["id"], "type": "group", "group_id": folder["id"],
                "name": folder["name"], "count": len(members),
                "private":folder.get('private',False),"locked":folder.get('locked',False),"public_name":folder.get('public_name'),"cover_url":folder.get('cover_url'),"privacy_scope":folder.get('privacy_scope','space:'+folder['id']),"privacy_scopes":folder.get('privacy_scopes',[]),
                "previews": [] if folder.get('locked') else [item['thumbnail']['url'] for item in members if item.get('thumbnail') and item['thumbnail'].get('url')][:4],
                "created_at": max(folder["created_at"], max((item["created_at"] for item in members),default=0))})
    visible.sort(key=lambda item: item["created_at"], reverse=True)
    return {"items": visible, "total": len(items), "speakers":sorted(speakers.values(), key=lambda row:row['name'].casefold()),
            "group": {key:active.get(key) for key in ('id','name','private','locked','privacy_scope','privacy_scopes')} if active else None}
