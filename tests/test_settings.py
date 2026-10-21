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
