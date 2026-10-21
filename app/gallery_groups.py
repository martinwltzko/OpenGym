"""Shared media folders. Dissolving a folder never deletes its contents."""
import json
import re
import time
import uuid
from pathlib import Path
from app.chat_store import ChatStore
from app.paths import PROJECT


class GalleryGroups:
    def __init__(self, database=None):
        self.store = ChatStore(database or PROJECT / "data" / "opengym.sqlite3")
        with self.store.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS gallery_groups (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS gallery_members (
                    image TEXT PRIMARY KEY, group_id TEXT NOT NULL REFERENCES gallery_groups(id) ON DELETE CASCADE
                );
            """)

    def snapshot(self):
        with self.store.connect() as db:
            return [{"id": identity, "name": name, "created_at": created,
                "images": [r[0] for r in db.execute("SELECT image FROM gallery_members WHERE group_id=? ORDER BY image", (identity,))]}
                for identity, name, created in db.execute("SELECT id,name,created_at FROM gallery_groups")]

    @staticmethod
    def validate_image(identity):
        from app.paths import OUTPUTS
        parts = str(identity).split("/")
        allowed = {"MOSS": ".png", "Qwen-Image": ".png", "Stable-Audio": ".wav", "ACE-Step": ".wav", "TTS": ".wav"}
        if len(parts)==3 and parts[0]=='plugins':
            if not re.fullmatch(r'[a-z][a-z0-9-]{1,47}',parts[1]) or Path(parts[2]).name!=parts[2] or '\\' in parts[2] or Path(parts[2]).suffix not in ('.wav','.png'):
                raise ValueError('Plugin-Medium nicht verfügbar.')
            folder=(OUTPUTS/'plugins'/parts[1]).resolve();path=(folder/parts[2]).resolve()
            if path.parent!=folder or not path.is_file():raise ValueError('Plugin-Medium nicht verfügbar.')
            return path
        if (len(parts) != 2 or parts[0] not in allowed or Path(parts[1]).name != parts[1]
                or "\\" in parts[1] or Path(parts[1]).suffix != allowed[parts[0]]):
            raise ValueError("Medium nicht verfügbar.")
        path = (OUTPUTS / parts[0] / parts[1]).resolve()
        if path.parent != (OUTPUTS / parts[0]).resolve() or not path.is_file():
            raise ValueError("Medium nicht verfügbar.")
        if path.suffix == ".wav":
            try:
                metadata = json.loads(path.with_suffix(".meta").read_text(encoding="utf-8"))
                if metadata.get("is_preview"):
                    raise ValueError("Stimmen-Hörproben werden über das Stimmenprofil verwaltet.")
            except (OSError, json.JSONDecodeError):
                raise ValueError("Audio-Metadaten nicht verfügbar.")
        return path

    @staticmethod
    def kind(path):
        if path.suffix == ".png": return "images"
        if path.parent.name == "TTS": return "speech"
        data = json.loads(path.with_suffix(".meta").read_text(encoding="utf-8"))
        if data.get('schema')=='opengym.voice.v1':return 'speech'
        return "sound" if data["parameters"].get("mode") == "sound_effects" else "music"

    def combine(self, image, target_image=None, target_group=None):
        kind = self.kind(self.validate_image(image))
        if target_image:
            if self.kind(self.validate_image(target_image)) != kind:
                raise ValueError("Nur Medien desselben Spaces-Tabs können gruppiert werden.")
            if image == target_image:
                raise ValueError("Ziehe ein Bild auf ein anderes Bild.")
        with self.store.connect() as db:
            identity = target_group
            if target_image:
                row = db.execute("SELECT group_id FROM gallery_members WHERE image=?", (target_image,)).fetchone()
                identity = row[0] if row else None
            if identity:
                if not db.execute("SELECT 1 FROM gallery_groups WHERE id=?", (identity,)).fetchone():
                    raise ValueError("Diese Gruppe wurde bereits aufgelöst.")
                for (member,) in db.execute("SELECT image FROM gallery_members WHERE group_id=?", (identity,)):
                    try: member_kind = self.kind(self.validate_image(member))
                    except (OSError, ValueError): continue
                    if member_kind != kind:
                        raise ValueError("Nur Medien desselben Spaces-Tabs können gruppiert werden.")
            elif target_image:
                identity = uuid.uuid4().hex
                db.execute("INSERT INTO gallery_groups VALUES (?,?,?)", (identity, "Neue Gruppe", time.time()))
            else:
                raise ValueError("Wähle ein Zielmedium oder eine Gruppe.")
            for member in [image, target_image] if target_image else [image]:
                db.execute("INSERT INTO gallery_members VALUES (?,?) ON CONFLICT(image) DO UPDATE SET group_id=excluded.group_id", (member, identity))
            db.execute("DELETE FROM gallery_groups WHERE id NOT IN (SELECT group_id FROM gallery_members)")
        return {"id": identity}

    def rename(self, identity, name):
        name = str(name or "").strip()
        if not name or len(name) > 80:
            raise ValueError("Bitte einen Gruppennamen mit 1 bis 80 Zeichen eingeben.")
        with self.store.connect() as db:
            if not db.execute("UPDATE gallery_groups SET name=? WHERE id=?", (name, identity)).rowcount:
                raise ValueError("Gruppe nicht verfügbar.")

    def dissolve(self, identity):
        with self.store.connect() as db:
            db.execute("DELETE FROM gallery_groups WHERE id=?", (identity,))

    def remove(self, image):
        with self.store.connect() as db:
            db.execute("DELETE FROM gallery_members WHERE image=?", (image,))
            db.execute("DELETE FROM gallery_groups WHERE id NOT IN (SELECT group_id FROM gallery_members)")

    def delete_image(self, image):
        path = self.validate_image(image)
        path.unlink()
        path.with_suffix(".meta").unlink(missing_ok=True)
        self.remove(image)
