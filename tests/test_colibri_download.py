import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


PACKAGE = Path(__file__).resolve().parents[1] / 'inference/Colibri'
sys.path.insert(0, str(PACKAGE))
try:
    spec = importlib.util.spec_from_file_location('deepseek_transfer', PACKAGE / 'download_deepseek.py')
    transfer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(transfer)
finally:
    sys.path.pop(0)


class DownloadPreservationTests(unittest.TestCase):
    def attempt(self, directory, item):
        package = directory / 'package'
        package.mkdir()
        (package / 'deepseek-manifest.json').write_text(json.dumps({'files': [item]}), encoding='utf-8')
        with patch.object(transfer, 'PACKAGE', package), patch.object(transfer, 'report'), patch.object(transfer, 'fetch') as fetch:
            with self.assertRaises(RuntimeError):
                transfer.download(directory, 8_000_000)
            fetch.assert_not_called()

    def test_existing_mismatched_weight_is_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary).resolve()
            target = directory / 'model.safetensors'
            target.write_bytes(b'original')
            self.attempt(directory, {'path': target.name, 'size': 100})
            self.assertEqual(target.read_bytes(), b'original')

    def test_complete_partial_with_wrong_checksum_is_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary).resolve()
            partial = directory / 'model.safetensors.part'
            partial.write_bytes(b'wrong')
            self.attempt(directory, {'path': 'model.safetensors', 'size': 5,
                                     'sha256': hashlib.sha256(b'right').hexdigest()})
            self.assertEqual(partial.read_bytes(), b'wrong')
            self.assertFalse((directory / 'model.safetensors').exists())

    def test_manifest_cannot_escape_selected_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            self.attempt(Path(temporary).resolve(), {'path': '../outside.safetensors', 'size': 100})


if __name__ == '__main__':
    unittest.main()
