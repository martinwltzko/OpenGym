import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.jobs import StudioJobs, BusyError
from app.models.registry import ModelRegistry
from app.audio import AudioService


class Engine:
    def __init__(self):
        self.released = 0
        self.calls = []
    def unload(self): self.released += 1
    def installed(self): return True
    def generate(self, request, context):
        self.calls.append(request)
        return {"files": []}


class Providers(unittest.TestCase):
    def test_remote_adapters_and_endpoints_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path=self.config(Path(directory))
            config=json.loads(path.read_text())
            config['providers']['small']['transport']='remote'
            with self.assertRaises(ValueError): ModelRegistry._validate(config)
            config['providers']['small'].pop('transport')
            config['providers']['small']['settings']['base_url']='https://example.invalid'
            with self.assertRaises(ValueError): ModelRegistry._validate(config)

    def config(self, root):
        path = root / 'models.json'
        path.write_text(json.dumps({'defaults': {'music': 'small'}, 'providers': {
            name: {'label': name, 'adapter': 'app.models.adapters:audio', 'capabilities': ['music'],
                   'settings': {'max_duration': 120, 'steps': 8, 'family': 'stable_audio'}}
            for name in ('small', 'replacement')}}))
        return path

    def test_binding_switch_is_lazy_and_persistent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); registry = ModelRegistry(self.config(root))
            binding = registry.binding('music')
            self.assertEqual(registry.engines, {})
            first, second = Engine(), Engine()
            registry.engines.update(small=first, replacement=second)
            self.assertTrue(binding.installed())
            registry.select('music', 'replacement')
            self.assertEqual(first.released, 1)
            self.assertEqual(binding.spec['id'], 'replacement')
            self.assertEqual(ModelRegistry(registry.path).spec('music')['id'], 'replacement')
            with self.assertRaises(ValueError): registry.select('chat', 'small')
            self.assertEqual(registry.spec('music')['id'], 'replacement')

    def test_queued_audio_keeps_selected_provider_and_parameters(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); registry=ModelRegistry(self.config(root))
            first, second=Engine(), Engine(); registry.engines.update(small=first,replacement=second)
            jobs=StudioJobs(root/'state.json'); gate=threading.Event()
            jobs.start('image','test',0,lambda c:gate.wait(2),lambda:None)
            service=AudioService(registry,jobs,lambda:None)
            request={'mode':'music','model':'replacement','prompt':'piano','duration':3,'randomize':False,'seed':7}
            queued=service.submit(request)
            request['prompt']='mutated'
            self.assertEqual(queued['queue'][0]['kind'],'sound')
            with self.assertRaises(BusyError): jobs.when_idle(lambda:registry.select('music','replacement'))
            gate.set();jobs.thread.join(3)
            jobs.thread.join(3)
            self.assertEqual(len(second.calls),1)
            self.assertFalse(first.calls)
            self.assertEqual(second.calls[0]['prompt'],'piano')
            self.assertEqual(jobs.snapshot()['kind'],'sound')
            with self.assertRaises(ValueError): service.submit(dict(request,duration=float('nan')))


if __name__ == '__main__': unittest.main()
