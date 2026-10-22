"""Explicitly resume the pinned DeepSeek checkpoint, one throttled file at a time."""
import argparse
import json
import os
import socket
import subprocess
import time
from pathlib import Path

from install import PACKAGE, ROOT, digest


STATUS = ROOT / 'data/monitoring/deepseek-transfer.json'
ATTEMPTS = 6


def file_length(path):
    # Windows can report stale directory sizes while curl has the file open.
    try:
        with path.open('rb') as stream:
            stream.seek(0, 2)
            return stream.tell()
    except FileNotFoundError:
        return 0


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
    """Retry from the latest byte offset; never reset or discard a partial file."""
    partial = target.with_name(target.name + '.part')
    if target.exists():
        if file_length(target) != size:
            raise RuntimeError('Existing file differs; left untouched: ' + target.name)
        return
    for attempt in range(1, ATTEMPTS + 1):
        offset = file_length(partial)
        if offset > size:
            raise RuntimeError('Partial file is oversized; left untouched: ' + partial.name)
        if offset < size:
            command = ['curl.exe', '--fail', '--location', '--proto', '=https', '--proto-redir', '=https',
                '--connect-timeout', '30', '--speed-limit', '1024', '--speed-time', '90',
                '--continue-at', str(offset), '--limit-rate', str(rate), '--silent', '--show-error',
                '--output', str(partial), url]
            process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            last_report = -float('inf')
            try:
                while process.poll() is None:
                    now = time.monotonic()
                    if now - last_report >= 10:
                        report('downloading', target.parent, rate, current_file=target.name,
                            resumed_at_bytes=offset, received_file_bytes=file_length(partial),
                            expected_file_bytes=size, attempt=attempt, curl_pid=process.pid)
                        last_report = now
                    time.sleep(1)
                _, stderr = process.communicate()
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill(); process.wait(timeout=10)
            received = file_length(partial)
            if received > size:
                raise RuntimeError('Partial file is oversized; left untouched: ' + partial.name)
            if received != size:
                error = (stderr or b'').decode('utf-8', errors='replace').strip()[-1000:]
                error = error or f'Incomplete transfer: {received}/{size} bytes (curl {process.returncode})'
                report('retrying', target.parent, rate, current_file=target.name, attempt=attempt,
                    resumed_at_bytes=received, expected_file_bytes=size, error=error)
                print(f'{target.name}: {error}; retained {received:,} bytes.', flush=True)
                if attempt == ATTEMPTS:
                    raise RuntimeError('Download failed after resumable retries: ' + target.name + ': ' + error)
                time.sleep(min(30, 3 * attempt))
                continue
        report('verifying', target.parent, rate, current_file=target.name,
            received_file_bytes=size, expected_file_bytes=size)
        if sha and digest(partial) != sha:
            raise RuntimeError('Checksum differs; partial file left untouched: ' + partial.name)
        partial.replace(target)
        print('Verified ' + target.name, flush=True)
        return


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
