"""Placement and OOM recovery with tiny real torch modules; no weights/downloads."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import torch
from diffusers import DiffusionPipeline, ModelMixin
from diffusers.utils.accelerate_utils import apply_forward_hook
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'app/models/moss_source'))
import inference_runtime as runtime
from gradio_app import GenerationConfig, ModelRunner, profile_defaults


class TinyModel(ModelMixin):
    def __init__(self):
        super().__init__()
        self.proj = torch.nn.Linear(4, 4)

    def forward(self, value):
        return self.proj(value)


class TinyVAE(TinyModel):
    def enable_tiling(self):
        pass

    @apply_forward_hook
    def decode(self, value):
        return self.proj(value)


class TinyPipeline(DiffusionPipeline):
    def __init__(self, transformer, text_encoder, vae):
        super().__init__()
        self.register_modules(transformer=transformer, text_encoder=text_encoder, vae=vae)
        self.seen = []

    def __call__(self, **kwargs):
        device = self._execution_device
        value = self.text_encoder(torch.ones(1, 4, device=device))
        for _ in self.progress_bar(range(3)):
            value = self.transformer(value)
            value = self.transformer(value)
            self.seen.append(self.transformer.device)
        return self.vae.decode(value)


class ResultPipeline:
    def __init__(self, mode):
        self._moss_offload_mode = mode
        self.transformer = SimpleNamespace(config=SimpleNamespace(num_layers=42))
        self.remove_all_hooks = Mock()


class Placement(unittest.TestCase):
    def make_pipe(self):
        pipe = TinyPipeline(TinyModel(), TinyModel(), TinyVAE())
        pipe.set_progress_bar_config(disable=True)
        return pipe

    def test_balanced_preserves_outputs_and_repeated_calls(self):
        pipe = self.make_pipe()
        with torch.no_grad():
            expected = pipe()
            with patch.object(torch.cuda, 'is_available', return_value=False):
                runtime.configure_pipeline(pipe, offload='balanced')
            for _ in range(2):
                stages, steps = [], []
                result = runtime.generate_with_progress(pipe, stages.append, lambda p, i, t, k: steps.append(i))
                torch.testing.assert_close(result, expected)
                self.assertEqual(stages, ['encode', 'denoise', 'decode'])
                self.assertEqual(steps, [0, 1, 2])
                self.assertEqual(pipe.transformer.device.type, 'cpu')
                self.assertEqual(pipe.vae.device.type, 'cpu')
            # Diffusers must not replace the mixed hooks with full-model offload.
            pipe.maybe_free_model_hooks()
            self.assertEqual(pipe._moss_offload_mode, 'balanced')
            self.assertTrue(any(p.device.type == 'meta' for p in pipe.text_encoder.parameters()))
            pipe.remove_all_hooks()
            self.assertTrue(all(p.device.type == 'cpu' for p in pipe.text_encoder.parameters()))

    def test_progress_failure_releases_models_and_restores_progress_bar(self):
        pipe = self.make_pipe()
        with patch.object(torch.cuda, 'is_available', return_value=False):
            runtime.configure_pipeline(pipe, offload='balanced')
        original = pipe.progress_bar
        release = [Mock(wraps=hook.offload) for hook in pipe._moss_offload_hooks]
        for hook, spy in zip(pipe._moss_offload_hooks, release):
            hook.offload = spy

        def cancelled(*args):
            raise RuntimeError('cancelled fixture')

        with torch.no_grad(), self.assertRaisesRegex(RuntimeError, 'cancelled fixture'):
            runtime.generate_with_progress(pipe, lambda stage: None, cancelled)
        self.assertEqual(pipe.progress_bar, original)
        self.assertTrue(all(spy.call_count == 2 for spy in release))
        pipe.remove_all_hooks()

    @unittest.skipUnless(torch.cuda.is_available(), 'requires a CUDA GPU')
    def test_dit_transfers_once_for_all_cfg_forwards_and_offloads_before_decode(self):
        pipe = self.make_pipe()
        runtime.configure_pipeline(pipe, offload='balanced')
        observed = []
        original_decode = pipe.vae.decode

        def decode(value):
            result = original_decode(value)
            observed.append((pipe.transformer.device.type, pipe.vae.device.type))
            return result

        pipe.vae.decode = decode
        with torch.no_grad(), patch.object(pipe.transformer, 'to', wraps=pipe.transformer.to) as move:
            runtime.generate_with_progress(pipe, lambda stage: None, lambda *args: None)
        cuda_moves = [call for call in move.call_args_list if call.args and str(call.args[0]).startswith('cuda')]
        self.assertEqual(len(cuda_moves), 1)
        self.assertEqual(len(pipe.seen), 3)
        self.assertTrue(all(device.type == 'cuda' for device in pipe.seen))
        self.assertEqual(observed, [('cpu', 'cuda')])
        self.assertEqual(pipe.vae.device.type, 'cpu')
        pipe.remove_all_hooks()

    def test_auto_policy_and_config_validation(self):
        for budget, expected in [(12, 'balanced'), (16, 'balanced'), (24, 'model'), (48, 'none')]:
            pipe = Mock(vae=None)
            with self.subTest(budget=budget), patch.object(torch.cuda, 'is_available', return_value=True), \
                    patch.object(runtime, 'cuda_budget_gib', return_value=budget), \
                    patch('accelerate.cpu_offload_with_hook', return_value=(None, Mock())), \
                    patch('accelerate.cpu_offload'):
                runtime.configure_pipeline(pipe)
                self.assertEqual(pipe._moss_offload_mode, expected)
        self.assertEqual(profile_defaults('auto', 12), ('auto', 1024, 1024))
        self.assertEqual(GenerationConfig().offload, 'auto')
        for mode in ('auto', 'balanced', 'model', 'sequential', 'none'):
            GenerationConfig(prompt='fixture', offload=mode).validate()
        with self.assertRaises(ValueError):
            GenerationConfig(prompt='fixture', offload='invalid').validate()


class Recovery(unittest.TestCase):
    def test_auto_retries_same_seed_once_records_actual_mode_and_reuses_fallback(self):
        attempts = []
        fast, small = ResultPipeline('balanced'), ResultPipeline('sequential')

        def generate(pipe, *args, **kwargs):
            attempts.append((pipe._moss_offload_mode, kwargs['generator'].initial_seed()))
            if pipe is fast:
                raise torch.cuda.OutOfMemoryError('synthetic VRAM exhaustion')
            return SimpleNamespace(images=[Image.new('RGB', (2, 2))])

        with tempfile.TemporaryDirectory() as temporary, \
                patch('gradio_app.load_pipeline', side_effect=[fast, small]) as load, \
                patch('gradio_app.set_scheduler'), patch('gradio_app.generate_with_progress', side_effect=generate):
            runner = ModelRunner(temporary, local_files_only=True)
            config = GenerationConfig(prompt='fixture', seed=4291)
            with self.assertLogs('gradio_app', level='WARNING'):
                paths, metadata, _ = runner.generate('owner/model', config)
            record = json.loads(Path(metadata).read_text())
            self.assertEqual(record['parameters']['offload'], 'auto')
            self.assertEqual(record['memory_mode'], 'sequential')
            self.assertEqual(len(paths), 1)
            runner.generate('owner/model', config)
            self.assertEqual([call.args[1] for call in load.call_args_list], ['auto', 'sequential'])
            self.assertEqual(attempts, [('balanced', 4291), ('sequential', 4291), ('sequential', 4291)])
            self.assertEqual(fast.remove_all_hooks.call_count, 1)
            runner.unload()

    def test_explicit_modes_and_failed_fallback_do_not_retry_forever(self):
        for mode, expected_loads in [('balanced', 1), ('sequential', 1), ('auto', 2)]:
            def load(model, offload, *args):
                return ResultPipeline('balanced' if offload == 'auto' else offload)

            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temporary, \
                    patch('gradio_app.load_pipeline', side_effect=load) as loader, \
                    patch('gradio_app.set_scheduler'), patch('gradio_app.logger.warning'), \
                    patch('gradio_app.generate_with_progress', side_effect=torch.cuda.OutOfMemoryError('fixture')):
                runner = ModelRunner(temporary, local_files_only=True)
                with self.assertRaisesRegex(ValueError, 'GPU memory exhausted'):
                    runner.generate('owner/model', GenerationConfig(prompt='fixture', offload=mode))
                self.assertEqual(loader.call_count, expected_loads)
                self.assertIsNone(runner.pipe)
                self.assertFalse(list(Path(temporary).iterdir()))


if __name__ == '__main__':
    unittest.main()
