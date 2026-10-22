import hashlib
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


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

    def test_retry_resumes_after_newly_received_bytes_with_limit_and_timeouts(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / 'model.safetensors'
            partial = target.with_name(target.name + '.part')
            partial.write_bytes(b'abc')
            commands = []

            def launch(command, **kwargs):
                commands.append(command)
                with partial.open('ab') as stream:
                    stream.write(b'de' if len(commands) == 1 else b'fgh')
                process = Mock(pid=123, returncode=28 if len(commands) == 1 else 0)
                process.poll.return_value = process.returncode
                process.communicate.return_value = (None, b'timed out' if process.returncode else b'')
                return process

            with patch.object(transfer.subprocess, 'Popen', side_effect=launch), \
                    patch.object(transfer.time, 'sleep'), patch.object(transfer, 'report') as report:
                transfer.fetch('https://example.com/model', target, 8,
                               hashlib.sha256(b'abcdefgh').hexdigest(), 8_000_000)
            self.assertEqual(target.read_bytes(), b'abcdefgh')
            self.assertFalse(partial.exists())
            self.assertEqual([cmd[cmd.index('--continue-at') + 1] for cmd in commands], ['3', '5'])
            for command in commands:
                self.assertEqual(command[command.index('--limit-rate') + 1], '8000000')
                self.assertEqual(command[command.index('--connect-timeout') + 1], '30')
                self.assertEqual(command[command.index('--speed-time') + 1], '90')
            self.assertTrue(any(call.args[0] == 'retrying' for call in report.call_args_list))

    def test_retry_exhaustion_keeps_partial_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / 'model.safetensors'
            partial = target.with_name(target.name + '.part')
            partial.write_bytes(b'keep')
            process = Mock(pid=123, returncode=28)
            process.poll.return_value = 28
            process.communicate.return_value = (None, b'timed out')
            with patch.object(transfer.subprocess, 'Popen', return_value=process), \
                    patch.object(transfer.time, 'sleep'), patch.object(transfer, 'report'), \
                    patch.object(transfer, 'ATTEMPTS', 2):
                with self.assertRaisesRegex(RuntimeError, 'resumable retries'):
                    transfer.fetch('https://example.com/model', target, 8, rate=8_000_000)
            self.assertEqual(partial.read_bytes(), b'keep')
            self.assertFalse(target.exists())

    def test_completed_weights_are_skipped_without_hashing(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary).resolve()
            target = directory / 'model.safetensors'
            target.write_bytes(b'keep')
            package = directory / 'package'
            package.mkdir()
            (package / 'deepseek-manifest.json').write_text(json.dumps({
                'files': [{'path': target.name, 'size': 4}],
            }), encoding='utf-8')
            with patch.object(transfer, 'PACKAGE', package), patch.object(transfer, 'report'), \
                    patch.object(transfer, 'fetch') as fetch, patch.object(transfer, 'digest') as digest:
                transfer.download(directory, 8_000_000)
                fetch.assert_not_called()
                digest.assert_not_called()
            self.assertEqual(target.read_bytes(), b'keep')


if __name__ == '__main__':
    unittest.main()
