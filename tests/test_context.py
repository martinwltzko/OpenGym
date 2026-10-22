import unittest
from types import SimpleNamespace
from app.models.context import context_limits

class ConfiguredContext(unittest.TestCase):
    def test_foreground_and_background_windows_do_not_start_workers(self):
        resident=SimpleNamespace(gpu=SimpleNamespace(settings={'context_size':8192}),cpu=SimpleNamespace(settings={'context_size':4096}))
        self.assertEqual(context_limits(resident),{'context_size':8192,'background_context_size':4096})
        self.assertEqual(context_limits(SimpleNamespace(settings={'context_size':16384}))['context_size'],16384)
        self.assertIsNone(context_limits(SimpleNamespace())['context_size'])
