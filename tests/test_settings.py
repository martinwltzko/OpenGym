import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from app.credentials import Credentials
from app.settings import Settings


class LocalSettings(unittest.TestCase):
    @unittest.skipUnless(os.name == 'nt', 'Windows DPAPI')
    def test_download_token_encrypted_and_absent_from_public_response(self):
        with tempfile.TemporaryDirectory() as directory:
            credentials = Credentials(directory)
            value = 'hf_test_only_not_a_real_credential'
            credentials.save('huggingface', value, 'Hugging Face')
            self.assertEqual(credentials.get('huggingface'), value)
            self.assertNotIn(value.encode(), credentials.path('huggingface').read_bytes())
            self.assertNotIn(value, json.dumps(credentials.public()))
            self.assertTrue(credentials.public()[0]['configured'])
            with self.assertRaises(ValueError): credentials.path('../outside')

    def test_fresh_settings_tailscale_off_and_failed_toggle_rolls_back(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            with patch('app.settings.ROOT',root), patch('app.settings.threading.Thread.start'):
                settings=Settings(SimpleNamespace())
                self.assertFalse(settings.preferences['tailscale']['enabled'])
                with patch('app.settings.subprocess.run',return_value=SimpleNamespace(returncode=1)):
                    with self.assertRaises(ValueError): settings.tailscale(True)
                self.assertFalse(settings.preferences['tailscale']['enabled'])
                self.assertFalse(json.loads(settings.path.read_text())['tailscale']['enabled'])
                (root/'models').mkdir()
                (root/'models/example.gguf').write_bytes(b'GGUF')
                self.assertEqual(settings.browse('models')['entries'][0]['path'],'models/example.gguf')
                with self.assertRaises(ValueError): settings.browse('..')

    def test_uncensored_models_are_opt_in(self):
        from app.models.registry import ModelRegistry
        source=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'config').mkdir()
            (root/'config/models.optional.json').write_bytes((source/'config/models.optional.json').read_bytes())
            (root/'models.json').write_bytes((source/'config/models.default.json').read_bytes())
            models=ModelRegistry(root/'models.json')
            with patch('app.settings.ROOT',root), patch('app.settings.threading.Thread.start'):
                settings=Settings(SimpleNamespace(models=models))
                hidden={item['id'] for item in settings.snapshot()['catalog']}
                self.assertNotIn('rocinante-chat',hidden)
                with self.assertRaisesRegex(ValueError,'einblenden'): settings.install('rocinante-chat')
                with self.assertRaisesRegex(ValueError,'Sicherheitshinweis'): settings.show_uncensored(True)
                defaults=dict(models.config['defaults'])
                shown={item['id'] for item in settings.show_uncensored(True,accepted=True)['catalog']}
                self.assertEqual(shown-hidden,{'qwen-uncensored','rocinante-chat','lfm-uncensored','qwen-image-uncensored'})
                self.assertEqual(models.config['defaults'],defaults)
                self.assertTrue(shown-hidden<=set(models.config['providers']))
                settings.show_uncensored(False)
                self.assertFalse((shown-hidden)&set(models.config['providers']))
