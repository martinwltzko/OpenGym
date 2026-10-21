"""Check shared history, admission, cancellation and restart without loading weights."""
import json
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "MOSS"))
from studio_jobs import BusyError, StudioJobs
from chat_service import ChatService


class Engine:
    def __init__(self):
        self.started = threading.Event()
        self.finish = threading.Event()
        self.unloaded = False
        self.history = []

    @staticmethod
    def installed():
        return True

    def generate(self, messages, max_tokens, temperature, context, update):
        self.history = messages
        update("A shared", {"status": "streaming"})
        self.started.set()
        while not self.finish.wait(0.01):
            context.check()
        update("A shared reply.", {"status": "complete", "tokens": 4, "tokens_per_second": 20, "seconds": 0.2})

    def unload(self):
        self.unloaded = True


def main():
    with tempfile.TemporaryDirectory(prefix="chat-check-", dir=ROOT / "cache") as directory:
        root = Path(directory)
        jobs = StudioJobs(root / "job.json")
        engine = Engine()
        released = []
        chat = ChatService(jobs, lambda: released.append(True), root, engine)
        first = chat.snapshot()["current"]
        job = chat.send("Test the shared chat.", first)
        assert engine.started.wait(2)
        assert chat.snapshot()["messages"][-1]["content"] == "A shared"
        assert released and jobs.snapshot()["kind"] == "chat"
        for action in (lambda: chat.send("Overlapping", first),
                       lambda: jobs.start("MOSS", "Image", 42, lambda c: None, lambda: None)):
            try:
                action()
            except BusyError:
                pass
            else:
                raise AssertionError("Concurrent request was accepted")
        jobs.cancel(job["id"])
        jobs.thread.join(2)
        assert jobs.snapshot()["phase"] == "cancelled" and engine.unloaded
        assert chat.snapshot()["messages"][-1]["content"].endswith("*Reply stopped.*")
        engine.finish.set()
        chat.send("Remember the earlier message.", first)
        jobs.thread.join(2)
        assert jobs.snapshot()["phase"] == "completed"
        assert engine.history[1]["content"] == "Test the shared chat."
        assert len(chat.snapshot()["messages"]) == 4
        restored = ChatService(jobs, lambda: None, root, Engine())
        assert restored.snapshot()["messages"] == chat.snapshot()["messages"]
        assert restored.snapshot()["current"] == first
        second = chat.new()["current"]
        assert second != first and len(chat.snapshot()["choices"]) == 2
        try:
            chat.send("Unknown conversation", "missing")
        except ValueError:
            pass
        else:
            raise AssertionError("A stale client sent into another conversation")
        chat.select(first)
        assert len(chat.snapshot()["messages"]) == 4
        # A stopped server must never keep a loading bubble after recovery.
        path = chat.directory / f"{first}.meta"
        saved = json.loads(path.read_text(encoding="utf-8"))
        saved["messages"][-1].update(status="streaming", content="Unfinished")
        chat.store.save(saved)
        interrupted = ChatService(jobs, lambda: None, root, Engine())
        assert interrupted.snapshot()["messages"][-1]["content"].endswith("*Reply stopped.*")
    report = {"passed": True, "shared_streaming": True, "image_chat_exclusion": True,
              "cross_client_cancellation": True, "partial_reply_preserved": True,
              "multi_turn_context": True, "persistent_history": True,
              "conversation_switching": True, "stale_client_rejected": True, "restart_recovery": True}
    (ROOT / "logs" / "chat-check.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
