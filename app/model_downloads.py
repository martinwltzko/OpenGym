"""Resumable, throttled downloads shared by local model installers."""
import hashlib
import subprocess
import time


def file_length(path):
    # Windows can report stale directory sizes while curl has the file open.
    try:
        with path.open('rb') as stream:
            stream.seek(0, 2)
            return stream.tell()
    except FileNotFoundError:
        return 0

def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def download_file(url, target, size, sha=None, rate=8_000_000, *, attempts=6, report=None):
    """Retry from the latest byte offset; never reset or discard a partial file."""
    report = report or (lambda *args, **kwargs: None)
    partial = target.with_name(target.name + '.part')
    if target.exists():
        if file_length(target) != size:
            raise RuntimeError('Existing file differs; left untouched: ' + target.name)
        return
    for attempt in range(1, attempts + 1):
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
                if attempt == attempts:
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
