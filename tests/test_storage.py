import json
import tempfile
import unittest
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from app.storage import migrate
from app.model_files import installation_manifest
from app.settings import Settings


class StorageLayout(unittest.TestCase):
    def test_external_models_directory_preserves_receipts_and_browsing(self):
        with tempfile.TemporaryDirectory() as directory:
            base=Path(directory);root=base/'project';root.mkdir();external=base/'external';external.mkdir()
            models=root/'models'
            if os.name=='nt':
                subprocess.run(['cmd.exe','/c','mklink','/J',str(models),str(external)],check=True,capture_output=True)
            else:
                models.symlink_to(external,target_is_directory=True)
            weights=external/'ACE-Step';weights.mkdir();(weights/'weights.gguf').write_bytes(b'model')
            receipt=weights/'opengym-manifest.json';receipt.write_text('{"verified":true}')
            self.assertEqual(migrate(root),[])
            self.assertTrue(installation_manifest(models/'ACE-Step',root).is_file())
            self.assertEqual(installation_manifest(weights,root),installation_manifest(models/'ACE-Step',root))
            with patch('app.settings.ROOT',root), patch('app.settings.threading.Thread.start'):
                settings=Settings(SimpleNamespace())
                self.assertIn('models', [item['path'] for item in settings.browse()['entries']])
                self.assertEqual(settings.browse('models/ACE-Step')['entries'][0]['path'],'models/ACE-Step/weights.gguf')
                with self.assertRaises(ValueError): settings.browse('..')

    def test_move_weights_preserves_bytes_and_keeps_receipts_outside_models(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);old=root/'Audio/ACE-Step/models';old.mkdir(parents=True)
            (old/'weights.safetensors').write_bytes(b'model')
            (old/'opengym-manifest.json').write_text('{"verified":true}')
            (root/'data').mkdir();(root/'data/models.json').write_text(json.dumps({'weights':'Audio/ACE-Step/models'}))
            self.assertEqual(len(migrate(root)),1)
            weights=root/'models/ACE-Step'
            self.assertEqual((weights/'weights.safetensors').read_bytes(),b'model')
            self.assertFalse((weights/'opengym-manifest.json').exists())
            self.assertTrue(installation_manifest(weights,root).is_file())
            self.assertEqual(json.loads((root/'data/models.json').read_text())['weights'],'models/ACE-Step')
            self.assertEqual(migrate(root),[])

    def test_existing_target_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            for name in ('LLM/models','models/Qwen'):
                path=root/name;path.mkdir(parents=True);(path/'keep.gguf').write_bytes(b'keep')
            with self.assertRaises(RuntimeError):migrate(root)
            self.assertEqual((root/'LLM/models/keep.gguf').read_bytes(),b'keep')
