import json
import tempfile
import unittest
from pathlib import Path
from app.storage import migrate
from app.model_files import installation_manifest


class StorageLayout(unittest.TestCase):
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
