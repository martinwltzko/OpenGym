"""Exercise exclusive admission, cross-client cancellation and worker cleanup races."""
import json
import logging
import tempfile
import threading
import time
from pathlib import Path
from studio_jobs import StudioJobs, BusyError, status_html

ROOT = Path(__file__).resolve().parent


def main():
    with tempfile.TemporaryDirectory(prefix="job-check-", dir=ROOT / "cache") as temporary:
        state_file = Path(temporary) / "state.json"
        jobs = StudioJobs(state_file)
        barrier = threading.Barrier(16)
        cleanup_entered, release_cleanup = threading.Event(), threading.Event()
        work_ready = threading.Event()
        accepted, rejected = [], []

        def work(context):
            context.report(0.25, desc="Sampling · step 1/4")
            context.preview("test-frame-1.jpg", 1, 4)
            work_ready.set()
            while True:
                context.check()
                time.sleep(0.01)

        def cleanup():
            cleanup_entered.set()
            assert release_cleanup.wait(3)

        def client(index):
            barrier.wait()
            try:
                accepted.append(jobs.start("MOSS", "<script>example</script>", index, work, cleanup))
            except BusyError:
                rejected.append(index)

        clients = [threading.Thread(target=client, args=(index,)) for index in range(16)]
        for client_thread in clients:
            client_thread.start()
        for client_thread in clients:
            client_thread.join(3)
        assert len(accepted) == 1 and len(rejected) == 15
        assert work_ready.wait(2)
        first = jobs.snapshot()
        assert first["active"] and first["progress"] == 0.25
        assert first["preview"]["step"] == 1 and first["preview"]["total"] == 4
        assert "&lt;script&gt;" in status_html(first) and "<script>" not in status_html(first)
        jobs.cancel(first["id"])
        assert cleanup_entered.wait(2)
        assert jobs.snapshot()["active"] and jobs.snapshot()["phase"] == "cancelling"
        try:
            jobs.start("Qwen Image", "blocked during cleanup", 42, lambda c: None, lambda: None)
        except BusyError:
            pass
        else:
            raise AssertionError("A second job entered before GPU cleanup completed")
        release_cleanup.set()
        jobs.thread.join(3)
        assert not jobs.snapshot()["active"] and jobs.snapshot()["phase"] == "cancelled"

        waiting = threading.Event()

        def successful(context):
            context.report(0.5, desc="Editing image · step 5/10")
            assert waiting.wait(3)
            context.publish("Qwen Image", [], [], "Saved", 42)

        second = jobs.start("Qwen Image", "Second image", 42, successful, lambda: None)
        assert second["preview"] is None
        jobs.cancel(first["id"])  # A delayed click from an old page must not cancel a new generation.
        assert jobs.snapshot()["phase"] == "running" and jobs.snapshot()["id"] == second["id"]
        waiting.set()
        jobs.thread.join(3)
        final = jobs.snapshot()
        assert final["phase"] == "completed" and final["progress"] == 1 and not final["active"]
        assert final["results"]["Qwen Image"]["seed"] == 42
        final["results"].clear()
        assert jobs.snapshot()["results"]
        recovered = StudioJobs(state_file)
        assert recovered.snapshot()["phase"] == "completed" and recovered.snapshot()["results"]

        previous_logging = logging.root.manager.disable
        logging.disable(logging.CRITICAL)
        try:
            def broken(context):
                raise RuntimeError("Simulated inference failure")

            jobs.start("MOSS", "Failure", 42, broken, lambda: None)
            jobs.thread.join(3)
            assert jobs.snapshot()["phase"] == "failed" and not jobs.snapshot()["active"]
            def failed_cleanup():
                raise RuntimeError("Worker did not exit")

            jobs.start("MOSS", "Failed cleanup", 42, broken, failed_cleanup)
            jobs.thread.join(3)
            assert jobs.snapshot()["active"] and jobs.snapshot()["phase"] == "failed"
        finally:
            logging.disable(previous_logging)
        interrupted = StudioJobs(state_file)
        assert not interrupted.snapshot()["active"] and interrupted.snapshot()["phase"] == "interrupted"
    report = {"passed": True, "simultaneous_clients": 16, "accepted": 1, "rejected": 15,
              "locked_until_cleanup": True, "cross_client_cancel": True, "stale_cancel_ignored": True,
              "shared_results": True, "failure_recovery": True, "restart_recovery": True}
    (ROOT / "logs" / "job-check.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
