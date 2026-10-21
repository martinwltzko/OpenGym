"""Queue order, remote removal, cleanup exclusion and automatic idle release."""
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.jobs import StudioJobs, BusyError


class Scheduling(unittest.TestCase):
    def test_batch_items_survive_queue_and_pending_cancel_does_not_unload_current_engine(self):
        with tempfile.TemporaryDirectory() as directory:
            jobs=StudioJobs(Path(directory)/'state.json');gate=threading.Event();cancelled=[];unloaded=[]
            jobs.start('current','active',0,lambda c:gate.wait(3),lambda:unloaded.append(True))
            items=[{'id':'0','label':'line.wav','status':'queued'}]
            queued=jobs.submit('batch','export',0,lambda c:None,lambda:unloaded.append(True),items=items,on_cancel=lambda:cancelled.append(True))
            items[0]['label']='changed'
            self.assertEqual(jobs.snapshot()['queue'][0]['items'][0]['label'],'line.wav')
            jobs.cancel(queued['submission']['id'])
            self.assertTrue(cancelled);self.assertFalse(unloaded)
            gate.set();jobs.thread.join(3)
            def batch(context):
                context.item('0',status='running');context.item('0',status='completed',url='/test.wav')
            jobs.submit('batch','export',0,batch,lambda:None,items=items);jobs.thread.join(3)
            self.assertEqual(jobs.snapshot()['items'][0]['status'],'completed')

    def test_clear_finished_preserves_files_idle_timer_and_guards_new_jobs(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);image=root/'keep.png';image.write_bytes(b'output')
            jobs=StudioJobs(root/'state.json')
            def work(context):context.publish('MOSS',[str(image)],[], 'saved',42)
            saved=jobs.start('MOSS','prompt',42,work,lambda:None);jobs.thread.join(2)
            finished=jobs.snapshot()['finished_at']
            with self.assertRaises(ValueError):jobs.clear_completed('old-device-request')
            jobs.clear_completed(saved['id'])
            state=jobs.snapshot()
            self.assertEqual(state['phase'],'idle');self.assertFalse(state['results'])
            self.assertEqual(state['finished_at'],finished);self.assertEqual(image.read_bytes(),b'output')
            self.assertFalse(StudioJobs(root/'state.json').snapshot()['results'])
            gate=threading.Event();jobs.start('MOSS','next',0,lambda c:gate.wait(2),lambda:None)
            with self.assertRaises(BusyError):jobs.clear_completed(saved['id'])
            gate.set();jobs.thread.join(2)

    def test_queue_cancel_cleanup_and_idle_release(self):
        with tempfile.TemporaryDirectory() as directory:
            jobs = StudioJobs(Path(directory)/"state.json")
            cleanup_entered, cleanup_done, last_started, released = [threading.Event() for _ in range(4)]
            order = []
            def first(context):
                order.append("first")
                while True:
                    context.check()
                    time.sleep(.01)
            def cleanup():
                cleanup_entered.set()
                self.assertTrue(cleanup_done.wait(3))
            def last(context):
                order.append("last")
                last_started.set()
            first_job = jobs.submit("MOSS", "first", 1, first, cleanup)
            removed = jobs.submit("Qwen Image", "remove", 2, lambda c: order.append("removed"), lambda: None)
            queued = jobs.submit("MOSS", "last", 3, last, lambda: None)
            last_id = queued["submission"]["id"]
            self.assertEqual(queued["submission"]["position"], 2)
            jobs.cancel(removed["submission"]["id"])
            self.assertEqual(len(jobs.snapshot()["queue"]), 1)
            jobs.cancel(first_job["id"])
            self.assertTrue(cleanup_entered.wait(2))
            self.assertFalse(last_started.is_set())
            self.assertTrue(jobs.snapshot()["active"])
            jobs.enable_idle_release(released.set, timeout=.1, interval=.02)
            self.assertFalse(released.wait(.15))
            cleanup_done.set()
            self.assertTrue(last_started.wait(2))
            deadline = time.monotonic()+2
            while jobs.snapshot()["active"] and time.monotonic()<deadline:
                time.sleep(.01)
            self.assertEqual(jobs.snapshot()["id"], last_id)
            self.assertEqual(order, ["first", "last"])
            self.assertTrue(released.wait(2))
            self.assertTrue(jobs.snapshot()["memory_released"])
            self.assertFalse(jobs.snapshot()["queue"])

    def test_queued_settings_and_capacity(self):
        with tempfile.TemporaryDirectory() as directory:
            jobs = StudioJobs(Path(directory)/"state.json")
            gate = threading.Event()
            jobs.start("Qwen", "chat", 0, lambda c: gate.wait(3), lambda: None, kind="chat")
            for index in range(20):
                result = jobs.submit("MOSS", f"image {index}", index, lambda c: None, lambda: None)
                self.assertEqual(result["submission"]["position"], index+1)
            with self.assertRaises(BusyError):
                jobs.submit("MOSS", "overflow", 0, lambda c: None, lambda: None)
            for entry in list(jobs.snapshot()["queue"]):
                jobs.cancel(entry["id"])
            gate.set()
            jobs.thread.join(2)


if __name__ == "__main__":
    unittest.main()
