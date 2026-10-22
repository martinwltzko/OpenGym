"""Transactional SQLite chat storage. Flat Markdown and .meta files are exports."""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path


class ChatStore:
    def __init__(self, path, privacy=None, prefix='chat'):
        self.path = Path(path)
        self.privacy,self.prefix=privacy,prefix
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, updated_at REAL NOT NULL, metadata TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                    ordinal INTEGER NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL,
                    status TEXT, payload TEXT NOT NULL, PRIMARY KEY(conversation_id, ordinal)
                );
                CREATE TABLE IF NOT EXISTS preferences (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS deleted_conversations (id TEXT PRIMARY KEY);
                CREATE INDEX IF NOT EXISTS conversation_recent ON conversations(updated_at DESC);
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=NORMAL")
        db.execute('PRAGMA secure_delete=ON')
        try:
            with db:
                yield db
        finally:
            db.close()

    def load(self):
        with self.connect() as db:
            conversations = {}
            for identity, metadata in db.execute("SELECT id,metadata FROM conversations"):
                record = json.loads(metadata)
                record["messages"] = [json.loads(row[0]) for row in db.execute(
                    "SELECT payload FROM messages WHERE conversation_id=? ORDER BY ordinal", (identity,))]
                conversations[identity] = record
            return conversations

    def save(self, conversation):
        if conversation.get("temporary"):
            raise ValueError("Temporary conversations must never be persisted.")
        if self.privacy and self.privacy.protected(self.prefix+':'+conversation['id']):
            if conversation.get('_private_locked'):return
            conversation=self.privacy.pack_chat(conversation,self.prefix)
        messages = conversation["messages"]
        metadata = {key:value for key,value in conversation.items() if key != "messages"}
        with self.connect() as db:
            db.execute("INSERT INTO conversations VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
                "title=excluded.title, updated_at=excluded.updated_at, metadata=excluded.metadata",
                (conversation["id"], conversation["title"], conversation["updated_at"], json.dumps(metadata, ensure_ascii=False)))
            db.executemany("INSERT INTO messages VALUES (?,?,?,?,?,?) ON CONFLICT(conversation_id,ordinal) DO UPDATE SET "
                "role=excluded.role,content=excluded.content,status=excluded.status,payload=excluded.payload",
                [(conversation["id"], index, message["role"], message["content"], message.get("status"),
                  json.dumps(message, ensure_ascii=False)) for index,message in enumerate(messages)])
            db.execute("DELETE FROM messages WHERE conversation_id=? AND ordinal>=?", (conversation["id"],len(messages)))

    def one(self,identity,unlock=False):
        with self.connect() as db:
            row=db.execute('SELECT metadata FROM conversations WHERE id=?',(identity,)).fetchone()
            if not row:raise ValueError('Gespräch nicht verfügbar.')
            record=json.loads(row[0])
            record['messages']=[json.loads(row[0]) for row in db.execute('SELECT payload FROM messages WHERE conversation_id=? ORDER BY ordinal',(identity,))]
        return self.privacy.unpack_chat(record,self.prefix) if unlock and self.privacy else record

    def compact_storage(self):
        # Remove old cleartext pages and truncate SQLite's WAL after protection is enabled.
        with self.connect() as db:
            db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            db.execute('VACUUM')

    def deleted(self):
        with self.connect() as db:
            return {row[0] for row in db.execute("SELECT id FROM deleted_conversations")}

    def delete(self, identity):
        with self.connect() as db:
            # A tombstone prevents leftover legacy exports from re-importing a deleted chat.
            db.execute("INSERT OR IGNORE INTO deleted_conversations VALUES (?)", (identity,))
            db.execute("DELETE FROM conversations WHERE id=?", (identity,))

    def preference(self, key, value=None):
        with self.connect() as db:
            if value is not None:
                db.execute("INSERT INTO preferences VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(key,value))
                return value
            row = db.execute("SELECT value FROM preferences WHERE key=?",(key,)).fetchone()
            return row[0] if row else None
