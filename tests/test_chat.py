import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from app.chat import ChatService
from app.jobs import StudioJobs


class FakeEngine:
    def __init__(self):
        self.calls=0
        self.started=threading.Event()
        self.finish=threading.Event()
    def installed(self):
        return True
    def unload(self):
        pass
    def generate(self,messages,max_tokens,temperature,context,update):
        self.calls+=1
        update("Partial reply",{"status":"streaming"})
        self.started.set()
        while not self.finish.wait(.01):
            context.check()
        update("Complete reply",{"status":"complete"})


class Chats(unittest.TestCase):
    def test_temporary_chat_never_persists_and_disappears_on_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            jobs=StudioJobs(root/"jobs.json")
            engine=FakeEngine()
            chat=ChatService(jobs,lambda:None,root,engine)
            temporary=chat.new(temporary=True)["current"]
            chat.select(temporary)
            chat.send("UNIQUE-PRIVATE-TEXT-7391",temporary)
            self.assertTrue(engine.started.wait(2))
            engine.finish.set()
            jobs.thread.join(3)
            self.assertTrue(chat.snapshot(temporary)["temporary"])
            self.assertIsNone(chat.snapshot(temporary)["export_file"])
            self.assertNotIn(temporary,chat.store.load())
            for file in root.rglob("*"):
                if file.is_file():
                    self.assertNotIn(b"UNIQUE-PRIVATE-TEXT-7391",file.read_bytes(),str(file))
            restored=ChatService(jobs,lambda:None,root,FakeEngine())
            self.assertNotIn(temporary,restored.conversations)

    def test_delete_active_chat_cancels_and_cannot_resurrect(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            jobs=StudioJobs(root/"jobs.json")
            engine=FakeEngine()
            chat=ChatService(jobs,lambda:None,root,engine)
            identity=chat.snapshot()["current"]
            chat.send("Delete this",identity)
            self.assertTrue(engine.started.wait(2))
            # Keep a legacy export to verify the tombstone also wins over stale imports.
            stale=(chat.directory/(identity+".meta")).read_bytes()
            chat.delete(identity)
            jobs.thread.join(3)
            self.assertFalse(jobs.snapshot()["active"])
            self.assertNotIn(identity,chat.store.load())
            self.assertFalse((chat.directory/(identity+".md")).exists())
            self.assertFalse((chat.directory/(identity+".meta")).exists())
            with chat.store.connect() as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM messages WHERE conversation_id=?",(identity,)).fetchone()[0],0)
            (chat.directory/(identity+".meta")).write_bytes(stale)
            restored=ChatService(jobs,lambda:None,root,FakeEngine())
            self.assertNotIn(identity,restored.conversations)

    def test_view_and_create_while_busy_without_loading_or_mixing_messages(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            jobs=StudioJobs(root/"jobs.json")
            engine=FakeEngine()
            service=ChatService(jobs,lambda:None,root,engine)
            first=service.snapshot()["current"]
            second=service.new()["current"]
            service.select(first)
            self.assertEqual(engine.calls,0)
            job=service.send("First conversation",first)
            self.assertTrue(engine.started.wait(2))
            service.select(second)
            third=service.new()["current"]
            self.assertEqual(service.snapshot(first)["messages"][-1]["content"],"Partial reply")
            self.assertEqual(service.snapshot(second)["messages"],[])
            self.assertEqual(service.snapshot(third)["messages"],[])
            self.assertEqual(engine.calls,1)
            engine.finish.set()
            jobs.thread.join(3)
            records=service.store.load()
            self.assertEqual(records[first]["messages"][-1]["content"],"Complete reply")
            self.assertEqual(records[second]["messages"],[])
            self.assertEqual(records[third]["messages"],[])
            # Opening JSON exports cannot overwrite the SQLite source of truth.
            export=service.directory/(first+".meta")
            old=json.loads(export.read_text(encoding="utf-8"))
            old["messages"][-1]["content"]="Stale export"
            export.write_text(json.dumps(old),encoding="utf-8")
            restored=ChatService(jobs,lambda:None,root,FakeEngine())
            self.assertEqual(restored.snapshot(first)["messages"][-1]["content"],"Complete reply")
            with restored.store.connect() as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM messages").fetchone()[0],2)
            # Viewing a different chat never redirects a send to that conversation.
            service.send("Stay in the first conversation",first)
            jobs.thread.join(3)
            self.assertEqual(len(service.store.load()[first]["messages"]),4)
            self.assertEqual(service.store.load()[third]["messages"],[])

    def test_existing_exports_are_imported_once(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            output=root/"outputs"/"Qwen"
            output.mkdir(parents=True)
            identity="a"*32
            record={"schema":"opengym.chat.v1","id":identity,"title":"Existing chat","created_at":1,
                "updated_at":2,"model":"Previous model","messages":[{"role":"user","content":"Keep this"}]}
            (output/(identity+".meta")).write_text(json.dumps(record),encoding="utf-8")
            chat=ChatService(StudioJobs(root/"jobs.json"),lambda:None,root,FakeEngine())
            self.assertEqual(chat.snapshot(identity)["messages"][0]["content"],"Keep this")
            self.assertTrue((root/"opengym.sqlite3").is_file())


if __name__=="__main__":
    unittest.main()
