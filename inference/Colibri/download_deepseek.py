"""Explicitly resume the pinned DeepSeek checkpoint, one throttled file at a time."""
import argparse
import json
import os
import socket
import sys
import subprocess
import time
from pathlib import Path

from install import PACKAGE, ROOT

sys.path.insert(0, str(ROOT))
from app.model_downloads import file_length, download_file, digest


STATUS = ROOT / 'data/monitoring/deepseek-transfer.json'
ATTEMPTS = 6


def report(state, directory, rate, **details):
    STATUS.parent.mkdir(parents=True, exist_ok=True)
    temporary = STATUS.with_suffix('.tmp')
    temporary.write_text(json.dumps({
        'state': state, 'pid': os.getpid(), 'updated_at': time.time(),
        'directory': str(directory), 'bytes_per_second_limit': rate, **details,
    }, indent=2) + '\n', encoding='utf-8')
    for attempt in range(6):
        try:
            temporary.replace(STATUS)
            break
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(.05 * (attempt + 1))


def fetch(url, target, size, sha=None, rate=8_000_000):
    return download_file(url, target, size, sha, rate, attempts=ATTEMPTS, report=report)


def download(directory, rate):
    manifest = json.loads((PACKAGE / 'deepseek-manifest.json').read_text(encoding='utf-8'))
    for item in manifest['files']:
        target = (directory / item['path']).resolve()
        if not target.is_relative_to(directory):
            raise RuntimeError('Manifest path leaves the selected model directory.')
        partial = target.with_name(target.name + '.part')
        if partial.resolve().parent != target.parent:
            raise RuntimeError('Partial file leaves the selected model directory.')
        if target.exists():
            if target.stat().st_size != item['size']:
                raise RuntimeError('Existing file has a different size; left untouched: ' + target.name)
            # Previously completed files are retained without rereading tens of GB at startup.
            print('Already present: ' + target.name, flush=True)
            continue
        offset = file_length(partial)
        if offset > item['size']:
            raise RuntimeError('Partial file is oversized; left untouched: ' + partial.name)
        report('downloading', directory, rate, current_file=item['path'], resumed_at_bytes=offset)
        print(f'Resuming {target.name} at {offset:,} bytes; limit {rate:,} B/s', flush=True)
        if offset == item['size']:
            if item.get('sha256') and digest(partial) != item['sha256']:
                raise RuntimeError('Checksum differs; partial file left untouched: ' + partial.name)
            partial.replace(target)
        else:
            url = 'https://huggingface.co/' + manifest['repo'] + '/resolve/' + manifest['revision'] + '/' + item['path']
            fetch(url, target, item['size'], item.get('sha256'), rate)
    report('completed', directory, rate)
    print('Download complete. Newly downloaded weights passed SHA-256 verification.', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--rate', type=int, default=8_000_000, help='Bytes/second; maximum 8 MB/s')
    args = parser.parse_args()
    directory = args.directory.resolve()
    if not directory.is_dir() or directory == Path(directory.anchor):
        parser.error('Choose an existing model subdirectory.')
    if not 10_000 <= args.rate <= 8_000_000:
        parser.error('rate must be 10,000–8,000,000 bytes/second')
    with socket.socket() as gate:
        try:
            gate.bind(('127.0.0.1', 8877))
        except OSError:
            parser.exit(1, 'Another OpenGym download already occupies the download slot.\n')
        try:
            download(directory, args.rate)
        except BaseException as error:
            report('failed', directory, args.rate, error=str(error) or type(error).__name__)
            raise


if __name__ == '__main__':
    main()
