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
                CREATE TABLE IF NOT EXISTS gallery_order (
                    scope TEXT NOT NULL, item TEXT NOT NULL, position INTEGER NOT NULL,
                    PRIMARY KEY(scope,item)
                );
                CREATE TABLE IF NOT EXISTS gallery_chat_groups (
                    scope TEXT PRIMARY KEY, title TEXT NOT NULL,
                    group_id TEXT NOT NULL REFERENCES gallery_groups(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS gallery_chat_assets (
                    image TEXT PRIMARY KEY, scope TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS gallery_batch_groups (
                    scope TEXT PRIMARY KEY, group_id TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS gallery_batch_assets (
                    image TEXT PRIMARY KEY, scope TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS gallery_private_groups(group_id TEXT PRIMARY KEY, kind TEXT NOT NULL DEFAULT 'images');
            """)
            if 'kind' not in [row[1] for row in db.execute('PRAGMA table_info(gallery_private_groups)')]:
                db.execute("ALTER TABLE gallery_private_groups ADD COLUMN kind TEXT NOT NULL DEFAULT 'images'")

    def snapshot(self):
        with self.store.connect() as db:
            return [{"id": identity, "name": name, "created_at": created,
                "images": [r[0] for r in db.execute("SELECT image FROM gallery_members WHERE group_id=? ORDER BY image", (identity,))]}
                for identity, name, created in db.execute("SELECT id,name,created_at FROM gallery_groups")]

    def assign_chat(self, scope, title, image):
        """Group a chat's new images once; respect later manual moves or dissolution."""
        if not isinstance(scope,str) or not re.fullmatch(r'(?:chat|roleplay):[0-9a-f]{32}',scope):
            raise ValueError('Ungültiges Gespräch für die Bildgruppe.')
        if self.kind(self.validate_image(image))!='images':raise ValueError('Bitte ein Bild wählen.')
        title=str(title).strip()[:80] or 'Chat'
        from app.privacy import get_vault
        vault=get_vault(self.store.path.parent.parent if self.store.path.parent.name=='data' else self.store.path.parent)
        if vault.protected(scope):title='Geschützter Chat'
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM gallery_chat_assets WHERE image=?',(image,)).fetchone():return
            db.execute('INSERT INTO gallery_chat_assets VALUES (?,?)',(image,scope))
            if db.execute('SELECT 1 FROM gallery_members WHERE image=?',(image,)).fetchone():return
            row=db.execute('SELECT group_id,title FROM gallery_chat_groups WHERE scope=?',(scope,)).fetchone()
            if row:
                identity,old_title=row
                db.execute('UPDATE gallery_groups SET name=? WHERE id=? AND name=?',(title,identity,old_title))
                db.execute('UPDATE gallery_chat_groups SET title=? WHERE scope=?',(title,scope))
            else:
                identity=uuid.uuid4().hex
                db.execute('INSERT INTO gallery_groups VALUES (?,?,?)',(identity,title,time.time()))
                db.execute('INSERT INTO gallery_chat_groups VALUES (?,?,?)',(scope,title,identity))
            db.execute('INSERT INTO gallery_members VALUES (?,?)',(image,identity))
        return identity

    def assign_voice(self, scope, title, asset):
        if not re.fullmatch(r'(?:chat|roleplay):[a-f0-9]{32}',scope) or not re.fullmatch(r'TTS/[A-Za-z0-9_-]+\.wav',asset):raise ValueError('Ungültige Sprachzuordnung.')
        from app.paths import OUTPUTS
        path=(OUTPUTS/asset).resolve()
        if path.parent!=(OUTPUTS/'TTS').resolve() or not path.is_file():raise ValueError('Sprachnachricht nicht verfügbar.')
        from app.privacy import get_vault
        vault=get_vault(OUTPUTS.parent);title='Geschützter Chat' if vault.protected(scope) else str(title).strip()[:80] or 'Chat'
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM gallery_chat_assets WHERE image=?',(asset,)).fetchone():return
            db.execute('INSERT INTO gallery_chat_assets VALUES (?,?)',(asset,scope))
            row=db.execute('SELECT group_id,title FROM gallery_chat_groups WHERE scope=?',('voice:'+scope,)).fetchone()
            if row:
                identity,old=row
                db.execute('UPDATE gallery_groups SET name=? WHERE id=? AND name=?',(title,identity,old))
                db.execute('UPDATE gallery_chat_groups SET title=? WHERE scope=?',(title,'voice:'+scope))
            else:
                identity=uuid.uuid4().hex
                db.execute('INSERT INTO gallery_groups VALUES (?,?,?)',(identity,title,time.time()))
                db.execute('INSERT INTO gallery_chat_groups VALUES (?,?,?)',('voice:'+scope,title,identity))
            if not db.execute('SELECT 1 FROM gallery_members WHERE image=?',(asset,)).fetchone():db.execute('INSERT INTO gallery_members VALUES (?,?)',(asset,identity))
        return identity

    @staticmethod
    def _ordered(items, ranks):
        # New generations stay at the front; saved items retain the user's order.
        return sorted(items, key=lambda item: (0, -item['created_at'], item['id'])
                      if item['id'] not in ranks else (1, ranks[item['id']], item['id']))

    def assign_batch(self, plugin, batch, title, image):
        if not re.fullmatch(r'[a-z][a-z0-9-]{1,47}',plugin) or not re.fullmatch('[a-f0-9]{32}',batch):
            raise ValueError('Ungültiger Bild-Batch.')
        if not re.fullmatch(r'(?:MOSS|Qwen-Image)/[A-Za-z0-9_-]+\.png',image):
            raise ValueError('Ungültige Batch-Ausgabe.')
        scope=plugin+':'+batch
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM gallery_batch_assets WHERE image=?',(image,)).fetchone():return
            db.execute('INSERT INTO gallery_batch_assets VALUES (?,?)',(image,scope))
            row=db.execute('SELECT group_id FROM gallery_batch_groups WHERE scope=?',(scope,)).fetchone()
            if row:
                identity=row[0]
                # Manual dissolution is permanent, including while the batch is still running.
                if not db.execute('SELECT 1 FROM gallery_groups WHERE id=?',(identity,)).fetchone():return
            else:
                identity=uuid.uuid4().hex
                db.execute('INSERT INTO gallery_groups VALUES (?,?,?)',(identity,str(title)[:80],time.time()))
                db.execute('INSERT INTO gallery_batch_groups VALUES (?,?)',(scope,identity))
            if not db.execute('SELECT 1 FROM gallery_members WHERE image=?',(image,)).fetchone():
                db.execute('INSERT INTO gallery_members VALUES (?,?)',(image,identity))
        return identity

    def ordered(self, items, group=None):
        with self.store.connect() as db:
            ranks = dict(db.execute('SELECT item,position FROM gallery_order WHERE scope=?', (group or 'images',)))
        return self._ordered(items, ranks)

    def move(self, items, identity, target, position='before', group=None):
        if position not in ('before', 'after') or identity == target:
            raise ValueError('Ungültige Bildreihenfolge.')
        available = {item['id'] for item in items}
        if not isinstance(identity, str) or not isinstance(target, str) or identity not in available or target not in available:
            raise ValueError('Das Bild oder die Gruppe ist nicht mehr verfügbar.')
        scope = group or 'images'
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            ranks = dict(db.execute('SELECT item,position FROM gallery_order WHERE scope=?', (scope,)))
            order = [item['id'] for item in self._ordered(items, ranks)]
            order.remove(identity)
            index = order.index(target) + (position == 'after')
            order.insert(index, identity)
            db.execute('DELETE FROM gallery_order WHERE scope=?', (scope,))
            db.executemany('INSERT INTO gallery_order VALUES (?,?,?)', [(scope, item, index) for index, item in enumerate(order)])
        return order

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
                from app.privacy import get_vault
                metadata = get_vault(OUTPUTS.parent).json(path.with_suffix('.meta'))
                if metadata.get("is_preview"):
                    raise ValueError("Stimmen-Hörproben werden über das Stimmenprofil verwaltet.")
            except (OSError, json.JSONDecodeError):
                raise ValueError("Audio-Metadaten nicht verfügbar.")
        return path

    @staticmethod
    def kind(path):
        if path.suffix == ".png": return "images"
        if path.parent.name == "TTS": return "speech"
        from app.privacy import get_vault
        from app.paths import OUTPUTS
        data = get_vault(OUTPUTS.parent).json(path.with_suffix('.meta'))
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
            db.execute("DELETE FROM gallery_groups WHERE id NOT IN (SELECT group_id FROM gallery_members) AND id NOT IN (SELECT group_id FROM gallery_private_groups)")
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
            db.execute('DELETE FROM gallery_order WHERE scope=? OR item=?', (identity, 'group:'+identity))

    def remove(self, image):
        with self.store.connect() as db:
            db.execute("DELETE FROM gallery_members WHERE image=?", (image,))
            db.execute("DELETE FROM gallery_groups WHERE id NOT IN (SELECT group_id FROM gallery_members) AND id NOT IN (SELECT group_id FROM gallery_private_groups)")

    def delete_image(self, image):
        path = self.validate_image(image)
        path.unlink()
        path.with_suffix(".meta").unlink(missing_ok=True)
        self.remove(image)
        with self.store.connect() as db:
            db.execute('DELETE FROM gallery_order WHERE item=?', (image,))
