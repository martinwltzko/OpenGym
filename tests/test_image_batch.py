import json
import shutil
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from app.jobs import StudioJobs
from app.plugins import PluginManager


ROOT = Path(__file__).resolve().parents[1]


class ImageBatch(unittest.TestCase):
    def setup_plugin(self, root):
        (root / 'plugins').mkdir()
        shutil.copyfile(ROOT / 'plugins/image-batch.zip', root / 'plugins/image-batch.zip')
        settings = SimpleNamespace(preferences={}, lock=threading.RLock(), _save_preferences=lambda: None)
        calls = []

        class Engine:
            def installed(self): return True
            def unload(self): pass
            def edit(self, sources, prompt, size, steps, seed, progress, preview=None):
                self_test.assertEqual(len(sources), 1)
                with Image.open(sources[0]) as image:
                    calls.append((prompt, image.getpixel((0, 0)), size, steps, seed))
                    directory = root / 'outputs/Qwen-Image'
                    directory.mkdir(parents=True, exist_ok=True)
                    target = directory / f'result-{len(calls)}.png'
                    image.save(target)
                metadata = {'model': 'Qwen Image', 'parameters': {'prompt': prompt, 'seed': seed}}
                target.with_suffix('.meta').write_text(json.dumps(metadata), encoding='utf-8')
                return str(target), [str(target)], metadata['parameters']

        self_test = self
        engine = Engine()
        models = SimpleNamespace(spec=lambda role, identity: {'id': identity, 'label': 'Test image editor'},
                                 engine=lambda role, identity: engine)
        jobs = StudioJobs(root / 'data/jobs.json')
        studio = SimpleNamespace(settings=settings, models=models, jobs=jobs, prepare_engine=lambda engine: None)
        manager = PluginManager(studio, root)
        self.assertFalse(manager.snapshot()[0]['enabled'])
        manager.toggle('image-batch', True)
        service = manager.active('image-batch')['service']
        source = root / 'upload.png'
        Image.new('RGB', (8, 8), 'red').save(source)
        service.resolve_source = lambda token: source
        return service, jobs, calls, source

    def wait(self, jobs):
        deadline = time.monotonic() + 8
        while jobs.snapshot()['active'] and time.monotonic() < deadline:
            jobs.thread.join(.05)
        self.assertFalse(jobs.snapshot()['active'])

    @staticmethod
    def request(count=3):
        return {'images': [{'source': 'upload:test.png', 'name': f'Photo {index}.png'} for index in range(count)],
                'model': 'test-edit', 'prompt': 'Make it snowy.', 'size': 768, 'steps': 10, 'seed': 42, 'randomize': False}

    def test_separate_requests_snapshot_inputs_exports_and_safe_deletion(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary); service, jobs, calls, source = self.setup_plugin(root)
            gate = threading.Event()
            jobs.start('unrelated', 'busy', 0, lambda job: gate.wait(5), lambda: None)
            data = self.request()
            submitted = service.generate(data)
            queued = jobs.snapshot()['queue']
            self.assertEqual(len(queued), 3)
            self.assertEqual(len({row['id'] for row in queued}), 3)
            self.assertEqual([row['prompt'] for row in queued], ['Make it snowy.'] * 3)
            Image.new('RGB', (8, 8), 'blue').save(source)
            data['prompt'] = 'Changed after submission'
            data['images'].clear()
            gate.set(); self.wait(jobs)
            self.assertEqual(calls, [('Make it snowy.', (255, 0, 0), 768, 10, 42)] * 3)
            batch = service.history()['items'][0]
            self.assertTrue(all(row['status'] == 'completed' for row in batch['items']))
            from app.gallery_groups import GalleryGroups
            groups=GalleryGroups(root/'data/opengym.sqlite3').snapshot()
            self.assertEqual(len(groups),1)
            self.assertEqual(len(groups[0]['images']),3)
            self.assertEqual(batch['group_id'],groups[0]['id'])
            with zipfile.ZipFile(service.download(submitted['id'])) as package:
                self.assertEqual(sum(name.endswith('.png') for name in package.namelist()), 3)
                self.assertIn('batch.json', package.namelist())
            exports = root / 'outputs/plugins/image-batch'
            self.assertEqual(len(list(exports.glob('*.meta'))), 3)
            self.assertFalse(any(path.is_dir() for path in exports.iterdir()))
            unrelated = root / 'outputs/Qwen-Image/unrelated.png'
            unrelated.write_bytes(b'unrelated')
            service.delete(submitted['id'])
            self.assertEqual(list(exports.iterdir()), [])
            self.assertEqual(list(service.inputs.iterdir()), [])
            self.assertTrue(source.is_file())
            self.assertEqual(list((root / 'outputs/Qwen-Image').iterdir()), [unrelated])

    def test_one_cancel_does_not_remove_other_edits(self):
        with tempfile.TemporaryDirectory() as temporary:
            service, jobs, calls, _ = self.setup_plugin(Path(temporary))
            gate = threading.Event()
            jobs.start('unrelated', 'busy', 0, lambda job: gate.wait(5), lambda: None)
            submitted = service.generate(self.request())
            service.cancel({'id': submitted['id'], 'item': 1})
            self.assertEqual(len(jobs.snapshot()['queue']), 2)
            gate.set(); self.wait(jobs)
            self.assertEqual(len(calls), 2)
            self.assertEqual([item['status'] for item in service.history()['items'][0]['items']], ['completed', 'cancelled', 'completed'])

    def test_full_queue_rejects_entire_batch_and_removes_only_prepared_copies(self):
        with tempfile.TemporaryDirectory() as temporary:
            service, jobs, calls, source = self.setup_plugin(Path(temporary))
            gate = threading.Event()
            jobs.start('unrelated', 'busy', 0, lambda job: gate.wait(5), lambda: None)
            for index in range(20):
                jobs.submit('unrelated', str(index), 0, lambda job: None, lambda: None)
            with self.assertRaisesRegex(ValueError, 'Plätze'):
                service.generate(self.request())
            self.assertEqual(len(jobs.snapshot()['queue']), 20)
            self.assertEqual(service.history()['items'], [])
            self.assertEqual(list(service.inputs.iterdir()), [])
            self.assertTrue(source.exists())
            gate.set(); self.wait(jobs)
            self.assertEqual(calls, [])

    def test_batch_cancel_preserves_unrelated_queue_and_restart_marks_interrupted(self):
        with tempfile.TemporaryDirectory() as temporary:
            service, jobs, calls, _ = self.setup_plugin(Path(temporary))
            gate = threading.Event(); marker = []
            jobs.start('unrelated', 'busy', 0, lambda job: gate.wait(5), lambda: None)
            submitted = service.generate(self.request())
            jobs.submit('unrelated', 'keep', 0, lambda job: marker.append(True), lambda: None)
            with self.assertRaises(ValueError): service.delete(submitted['id'])
            service.cancel({'id': submitted['id']})
            self.assertEqual(len(jobs.snapshot()['queue']), 1)
            self.assertTrue(all(item['status'] == 'cancelled' for item in service.history()['items'][0]['items']))
            gate.set(); self.wait(jobs)
            self.assertEqual(marker, [True]); self.assertEqual(calls, [])
            service.batches[submitted['id']]['items'][0]['status'] = 'queued'; service.save()
            reopened = type(service)(service.context)
            self.assertEqual(reopened.history()['items'][0]['items'][0]['status'], 'interrupted')

    def test_protected_batch_hides_history_requires_unlock_and_exports_only_in_memory(self):
        import io
        from app.privacy.service import PrivacyService
        from app.privacy.vault import viewer,Locked
        from app.privacy.crypto import MAGIC
        from test_privacy import credentials
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            with patch('app.paths.OUTPUTS',root/'outputs'):
                service,jobs,_,_=self.setup_plugin(root)
                result=service.generate(self.request(2));self.wait(jobs)
                batch=service.history()['items'][0];scope='space:'+batch['group_id']
                archive=service.download(result['id']);self.assertTrue(archive.is_file())
                studio=SimpleNamespace(jobs=jobs,plugins=SimpleNamespace(loaded={'image-batch':{'service':service}}))
                privacy=PrivacyService(studio,service.vault)
                _,config,key=credentials(scope);session=viewer.set('fixture-browser')
                try:
                    privacy.protect(scope,config,key,{'name':'Protected fixture'})
                    self.assertFalse(archive.exists())
                    for item in batch['items']:
                        self.assertTrue((root/'outputs'/item['asset']).read_bytes().startswith(MAGIC))
                        self.assertTrue((service.context.outputs/item['output']).read_bytes().startswith(MAGIC))
                    privacy.lock(scope)
                    locked=service.history()['items'][0]
                    self.assertTrue(locked['locked']);self.assertEqual(locked['items'],[])
                    self.assertNotIn('Make it snowy',json.dumps(locked))
                    with self.assertRaises(Locked):service.download(result['id'])
                    with self.assertRaises(Locked):service.delete(result['id'])
                    privacy.unlock(scope,key)
                    response=service.download(result['id'])
                    with zipfile.ZipFile(io.BytesIO(response.body)) as bundle:
                        self.assertTrue(bundle.read('01.png').startswith(b'\x89PNG'))
                    self.assertFalse(archive.exists())
                    service.delete(result['id'])
                    self.assertEqual(service.history()['items'],[])
                finally:viewer.reset(session)

    def test_transient_windows_file_lock_retries_without_losing_batch_status(self):
        with tempfile.TemporaryDirectory() as temporary:
            service,_,_,_=self.setup_plugin(Path(temporary));replace=Path.replace;attempts=[]
            def transient(path,target):
                if path==service.path.with_suffix('.tmp'):
                    attempts.append(True)
                    if len(attempts)<3:raise PermissionError('Synthetic Windows file lock')
                return replace(path,target)
            with patch.object(Path,'replace',transient):service.save()
            self.assertEqual(len(attempts),3)
            self.assertEqual(json.loads(service.path.read_text()),{})


if __name__ == '__main__': unittest.main()
