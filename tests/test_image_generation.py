"""Synthetic image batches: no model startup, user media, chats or downloads."""
import ast
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.image_generation import ImageGenerationBatch, batch_size
from app.jobs import StudioJobs


class Engine:
    def __init__(self, root, pause_at=None, fail_at=None):
        self.root, self.pause_at, self.fail_at = root, pause_at, fail_at
        self.calls = []; self.entered = threading.Event(); self.resume = threading.Event(); self.released = False

    def installed(self): return True
    def validate(self, config): pass
    def unload(self): self.released = True

    def generate(self, config, report, preview=None):
        self.calls.append(config)
        if len(self.calls) == self.pause_at:
            self.entered.set()
            while not self.resume.wait(.01): report(0, desc='Loading model')
        if len(self.calls) == self.fail_at: raise ValueError('Synthetic image failure')
        report((1, 2), desc='Sampling · step 1/2')
        folder = self.root / 'outputs/MOSS'; folder.mkdir(parents=True, exist_ok=True)
        path = folder / f'fixture_{len(self.calls)}.png'
        path.write_bytes(b'SYNTHETIC_IMAGE')
        metadata = path.with_suffix('.meta'); metadata.write_text(json.dumps({'parameters':config}), encoding='utf-8')
        if preview: preview(path, 1, 2)
        report(1, desc='Complete')
        return [str(path)], str(metadata), 'Synthetic image saved'


def finish(jobs):
    deadline = time.monotonic() + 12
    while jobs.snapshot()['active'] and time.monotonic() < deadline:
        jobs.thread.join(.02)
    if jobs.snapshot()['active']: raise AssertionError('Synthetic batch did not finish')


class ImageGeneration(unittest.TestCase):
    def test_http_generation_selects_automatic_memory_placement(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from app import api
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            studio = SimpleNamespace(jobs=StudioJobs(root/'jobs.json'), generate=Mock(return_value={'queued': True}))
            with patch.object(api, 'ROOT', root/'inference/MOSS'), patch.object(api, 'OUTPUTS', root/'outputs'), \
                    patch('app.resources.ResourceMonitor', return_value=SimpleNamespace(snapshot=lambda: {})):
                application = FastAPI(); application.include_router(api.router(studio))
                with TestClient(application) as browser:
                    response = browser.post('/opengym/generate', json={'prompt': 'A neutral shape', 'steps': 50,
                        'size': 'Full · 1024', 'model': 'moss-sft'})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(studio.generate.call_args.args[9], 'Automatic · recommended')
                self.assertEqual(studio.generate.call_args.kwargs['model'], 'moss-sft')

    def batch(self, root, count, engine=None):
        engine = engine or Engine(root)
        config = {'prompt':'A neutral test shape', 'seed':2**32-2, 'num_images':1}
        prepared = []
        batch = ImageGenerationBatch(engine, config, count, 'MOSS', prepared.append, root)
        return batch, engine, prepared

    def test_count_bounds_do_not_silently_truncate(self):
        for value in (1, 100, '100', 100.0): self.assertEqual(batch_size(value), int(value))
        for value in (0, -1, 101, 1.5, True, None, float('inf'), float('nan'), 'invalid'):
            with self.subTest(value=value), self.assertRaises(ValueError): batch_size(value)

    def test_hundred_sequential_images_one_group_and_distinct_wrapped_seeds(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); batch, engine, prepared = self.batch(root, 100)
            jobs = StudioJobs(root/'state.json')
            jobs.submit('MOSS', 'Fixture batch', 42, batch, engine.unload, items=batch.items); finish(jobs)
            state = jobs.snapshot()
            self.assertEqual(state['phase'], 'completed'); self.assertEqual(state['progress'], 1)
            self.assertEqual(len(engine.calls), 100); self.assertEqual(prepared, [engine])
            self.assertTrue(all(call['num_images']==1 for call in engine.calls))
            self.assertEqual([call['seed'] for call in engine.calls[:3]], [2**32-2, 2**32-1, 0])
            self.assertEqual(len({call['seed'] for call in engine.calls}), 100)
            groups = batch.groups.snapshot(); self.assertEqual(len(groups), 1); self.assertEqual(len(groups[0]['images']), 100)
            self.assertTrue(all(row['status']=='completed' for row in state['items']))
            self.assertEqual(len(state['results']['MOSS']['images']), 100)
            metadata = json.loads((root/'outputs/MOSS/fixture_100.meta').read_text(encoding='utf-8'))
            self.assertEqual(metadata['generation_batch'], {'id':batch.identity, 'index':99, 'count':100})
            self.assertEqual(metadata['job_id'], state['id'])
            self.assertFalse(engine.released)  # The existing idle policy retains a reusable worker.

    def test_queue_reserves_one_slot_and_cancel_before_start_creates_no_folder(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); batch, engine, _ = self.batch(root, 100); jobs = StudioJobs(root/'state.json'); gate = threading.Event()
            jobs.start('other', 'Unrelated fixture', 0, lambda context:gate.wait(4), lambda:None)
            try:
                result = jobs.submit('MOSS', 'Queued batch', 42, batch, engine.unload, items=batch.items)
                self.assertEqual(len(jobs.snapshot()['queue']), 1)
                self.assertEqual(len(jobs.snapshot()['queue'][0]['items']), 100)
                jobs.cancel(result['submission']['id'])
                self.assertFalse(engine.calls); self.assertFalse(batch.groups.snapshot()); self.assertFalse(jobs.snapshot()['queue'])
            finally: gate.set(); finish(jobs)

    def test_cancel_keeps_finished_images_in_the_batch_group(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); engine = Engine(root, pause_at=2); batch, _, _ = self.batch(root, 100, engine); jobs = StudioJobs(root/'state.json')
            result = jobs.submit('MOSS', 'Cancel fixture', 42, batch, engine.unload, items=batch.items)
            try:
                self.assertTrue(engine.entered.wait(4)); jobs.cancel(result['id']); finish(jobs)
                self.assertEqual(jobs.snapshot()['phase'], 'cancelled'); self.assertTrue(engine.released)
                self.assertEqual(len(engine.calls), 2)
                self.assertEqual(batch.groups.snapshot()[0]['images'], ['MOSS/fixture_1.png'])
                self.assertTrue((root/'outputs/MOSS/fixture_1.png').is_file())
                states = [row['status'] for row in jobs.snapshot()['items']]
                self.assertEqual(states, ['completed'] + ['cancelled']*99)
            finally: engine.resume.set()

    def test_failure_and_manual_dissolution_preserve_completed_outputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); engine = Engine(root, pause_at=2, fail_at=3)
            batch, _, _ = self.batch(root, 5, engine); jobs = StudioJobs(root/'state.json')
            jobs.submit('MOSS', 'Dissolve fixture', 42, batch, engine.unload, items=batch.items)
            try:
                self.assertTrue(engine.entered.wait(4))
                batch.groups.dissolve(batch.groups.snapshot()[0]['id'])
                with self.assertLogs(level='ERROR'):
                    engine.resume.set(); finish(jobs)
                self.assertEqual(jobs.snapshot()['phase'], 'failed'); self.assertFalse(batch.groups.snapshot())
                self.assertTrue((root/'outputs/MOSS/fixture_1.png').exists()); self.assertTrue((root/'outputs/MOSS/fixture_2.png').exists())
                self.assertEqual(len(engine.calls), 3); self.assertTrue(engine.released)
            finally: engine.resume.set()

    def test_separate_submissions_get_separate_groups_and_single_images_stay_flat(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); engine = Engine(root); jobs = StudioJobs(root/'state.json')
            for count in (2, 3, 1):
                batch, _, _ = self.batch(root, count, engine)
                jobs.submit('MOSS', 'Same neutral prompt', 42, batch, engine.unload, items=batch.items); finish(jobs)
            groups = batch.groups.snapshot()
            self.assertEqual(sorted(len(group['images']) for group in groups), [2, 3])
            self.assertEqual(len({group['id'] for group in groups}), 2)
            self.assertTrue((root/'outputs/MOSS/fixture_6.png').exists())

    def test_public_generate_entrypoint_accepts_a_hundred_without_loading_the_app(self):
        # Compile just the handler: importing app.backend would load real user state.
        source = Path(__file__).resolve().parents[1]/'app/backend.py'
        function = next(node for node in ast.parse(source.read_text(encoding='utf-8')).body if isinstance(node, ast.FunctionDef) and node.name=='generate')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); engine = Engine(root); jobs = StudioJobs(root/'state.json'); gate = threading.Event()
            namespace = {'models':SimpleNamespace(engine=lambda *args:engine, spec=lambda *args:{'id':'moss-sft'}),
                'jobs':jobs, 'gr':SimpleNamespace(Error=ValueError), 'SIZES':{'Draft · 512':512**2}, 'MEMORY':{'fixture':'sequential'},
                'fit_size':lambda *args:(512,512), 'secrets':SimpleNamespace(randbelow=lambda value:42),
                'ImageGenerationBatch':ImageGenerationBatch, 'batch_size':batch_size,
                'prepare_engine':lambda engine:None, 'ROOT':root/'inference/MOSS'}
            exec(compile(ast.Module(body=[function], type_ignores=[]), str(source), 'exec'), namespace)
            jobs.start('other', 'Neutral fixture', 0, lambda context:gate.wait(4), lambda:None)
            try:
                namespace['generate']('Neutral shape','Draft · 512','1:1',10,3,42,False,100,'','fixture',True,'moss-sft')
                queued = jobs.snapshot()['queue']; self.assertEqual(len(queued), 1); self.assertEqual(len(queued[0]['items']), 100)
                jobs.cancel(queued[0]['id']); self.assertFalse(engine.calls)
            finally: gate.set(); finish(jobs)


if __name__ == '__main__': unittest.main()
