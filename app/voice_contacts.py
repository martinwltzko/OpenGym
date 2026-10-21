"""Named voice contacts with model-owned, read-only language capabilities."""
import json
import threading
import hashlib
import wave
from app.chat_store import ChatStore
from app.paths import PROJECT, OUTPUTS

LANGUAGES = ["Deutsch", "Englisch", "Chinesisch", "Japanisch", "Koreanisch", "Französisch",
             "Spanisch", "Italienisch", "Portugiesisch", "Russisch"]
PRESETS = {"Ryan": "Englisch", "Vivian": "Chinesisch", "Serena": "Chinesisch", "Aiden": "Englisch",
           "Eric": "Chinesisch", "Dylan": "Chinesisch", "Uncle_Fu": "Chinesisch", "Ono_Anna": "Japanisch", "Sohee": "Koreanisch"}
REGISTRY = PROJECT / "data" / "voice-contacts.json"
LOCK = threading.RLock()
MODEL_NAMES = {"preset": "Qwen3-TTS-12Hz-1.7B-CustomVoice", "clone": "Qwen3-TTS-12Hz-1.7B-Base"}


def contact_store():
    store = ChatStore(PROJECT / "data" / "opengym.sqlite3")
    with store.connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS voice_contacts (id TEXT PRIMARY KEY, name TEXT, portrait TEXT)")
    return store


def update_contact(identity, name=None, portrait=None):
    if identity not in {c["id"] for c in contacts()}:
        raise ValueError("Stimmenprofil nicht verfügbar.")
    if name is not None:
        name = str(name).strip()
        if not name or len(name) > 80:
            raise ValueError("Bitte einen Namen mit 1 bis 80 Zeichen eingeben.")
    with LOCK, contact_store().connect() as db:
        db.execute("INSERT OR IGNORE INTO voice_contacts(id) VALUES (?)", (identity,))
        if name is not None:
            db.execute("UPDATE voice_contacts SET name=? WHERE id=?", (name, identity))
            profile = PROJECT / "inference/TTS" / "voices" / (identity+".meta")
            if profile.is_file():
                patch_profile(identity,name=name)
        if portrait is not None:
            db.execute("UPDATE voice_contacts SET portrait=? WHERE id=?", (json.dumps(portrait), identity))


def patch_profile(identity, **values):
    if len(identity) != 32 or not identity.isalnum():
        raise ValueError("Stimmenprofil nicht verfügbar.")
    with LOCK:
        path = PROJECT / "inference/TTS" / "voices" / (identity+".meta")
        record = json.loads(path.read_text(encoding="utf-8"))
        record.update(values)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding="utf-8")
        temporary.replace(path)
        return record


def contacts():
    try:
        saved = json.loads(REGISTRY.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        saved = {}
    previews = {}
    for path in sorted((OUTPUTS / "TTS").glob("*.meta")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            if record.get("is_preview") and record.get("speaker") and record.get("language") == "German" and path.with_suffix(".wav").is_file():
                previews[record["speaker"]] = path.with_suffix(".wav").name
        except (ValueError, OSError):
            pass
    result = []
    for speaker, native in PRESETS.items():
        identity = "preset-"+speaker
        result.append({"id": identity, "name": saved.get(identity, {}).get("name", speaker.replace("_", " ")),
            "mode": "preset", "speaker": speaker, "profile": None, "languages": LANGUAGES,
            "native_language": native, "preview_file": previews.get(speaker),
            "portrait": saved.get(identity, {}).get("portrait"), "config": {"model":MODEL_NAMES["preset"], "speaker":speaker},
            "fingerprint": "preset:"+speaker})
    for path in (PROJECT / "inference/TTS" / "voices").glob("*.meta"):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            reference = path.with_suffix(".wav")
            fingerprint = hashlib.sha256(reference.read_bytes()+record["transcript"].encode("utf-8")).hexdigest()
            with wave.open(str(reference), "rb") as audio:
                duration = audio.getnframes()/audio.getframerate()
            result.append({"id": record["id"], "name": record["name"], "mode": "clone", "speaker": None,
                "profile": record["id"], "languages": LANGUAGES, "native_language": None,
                "preview_file": record.get("preview_file"), "portrait": saved.get(record["id"], {}).get("portrait"),
                "fingerprint":fingerprint,
                "config":{"model":MODEL_NAMES["clone"],"transcript":record["transcript"],"reference_seconds":round(duration,2),
                    "created_at":record.get("created_at"),"updated_at":record.get("updated_at",record.get("created_at"))}})
        except (ValueError, OSError, KeyError, wave.Error):
            pass
    with contact_store().connect() as db:
        overrides = {row[0]: row[1:] for row in db.execute("SELECT id,name,portrait FROM voice_contacts")}
    for contact in result:
        name, portrait = overrides.get(contact["id"], (None, None))
        if name:
            contact["name"] = name
        if portrait:
            contact["portrait"] = json.loads(portrait)
    return result
