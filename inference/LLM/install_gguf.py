"""Install a pinned GGUF; explicit local destinations may be on another drive."""
import argparse
import json
import os
import socket
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.model_downloads import download_file, file_length

PROVIDERS = {'nemo-chat': 'nemo-manifest.json', 'rocinante-chat': 'rocinante-manifest.json',
             'qwen-uncensored': 'qwen-uncensored-manifest.json', 'lfm-uncensored': 'lfm-uncensored-manifest.json'}


def manifest_for(identity, directory=None):
    source = ROOT / 'inference/LLM' / PROVIDERS[identity]
    manifest = json.loads(source.read_text(encoding='utf-8'))
    entry = manifest['files'][0]
    active_path = source
    if directory is None:
        config = json.loads((ROOT / 'data/models.json').read_text(encoding='utf-8'))
        active_path = ROOT / config['providers'][identity]['settings']['manifest_path']
        active = json.loads(active_path.read_text(encoding='utf-8'))
        if any(active.get(key) != manifest[key] for key in ('repository', 'revision')) or any(
                active['files'][0].get(key) != entry[key] for key in ('name', 'size', 'sha256')):
            raise ValueError('The local manifest differs from the pinned catalog entry.')
        manifest = active
        target = (active_path.parent / active['files'][0]['destination']).resolve()
    else:
        directory = directory.resolve()
        if str(directory).startswith(('\\\\', '//')) or directory == Path(directory.anchor):
            raise ValueError('Choose a local model subdirectory, not a drive root or network share.')
        target = directory / entry['name']
        active_path=ROOT/'data/model-manifests'/identity/'model-manifest.json'
        active_path.parent.mkdir(parents=True,exist_ok=True)
        manifest['files'][0]['destination']=str(target)
        manifest['receipt']='installation-ready.json'
        active_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        config_path=ROOT/'data/models.json'
        baseline=json.loads((ROOT/'config/models.default.json').read_text(encoding='utf-8'))
        config=json.loads(config_path.read_text(encoding='utf-8')) if config_path.exists() else baseline
        if identity not in baseline['providers']:
            baseline['providers'].update(json.loads((ROOT/'config/models.optional.json').read_text(encoding='utf-8'))['providers'])
        config['providers'].setdefault(identity,baseline['providers'][identity])
        config['providers'][identity]['settings']['manifest_path']=active_path.relative_to(ROOT).as_posix()
        temporary=config_path.with_suffix('.tmp')
        temporary.write_text(json.dumps(config,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        temporary.replace(config_path)
    if target.suffix.casefold() != '.gguf':
        raise ValueError('Expected a local GGUF destination.')
    return manifest, target, (active_path.parent / manifest['receipt']).resolve()


def install(identity, directory=None, wait=False):
    manifest, target, receipt = manifest_for(identity, directory)
    rate = 8_000_000
    status = ROOT / 'data/monitoring' / (identity + '-install.json')
    status.parent.mkdir(parents=True, exist_ok=True)

    def report(state, _directory=None, _rate=None, **details):
        temporary = status.with_suffix('.tmp')
        temporary.write_text(json.dumps({'state': state, 'pid': os.getpid(), 'updated_at': time.time(),
            'model': identity, 'destination': str(target), 'bytes_per_second_limit': rate, **details}, indent=2) + '\n', encoding='utf-8')
        temporary.replace(status)

    try:
        with socket.socket() as gate:
            if os.name == 'nt':
                gate.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            while True:
                try:
                    gate.bind(('127.0.0.1', 8877))
                    break
                except OSError:
                    if not wait:
                        raise RuntimeError('Another model download occupies the shared download slot.')
                    report('waiting', reason='Waiting for the shared 8 MB/s download slot.')
                    time.sleep(10)
            target.parent.mkdir(parents=True, exist_ok=True)
            entry = manifest['files'][0]
            if target.exists():
                if file_length(target) != entry['size']:
                    raise RuntimeError('Existing file differs; left untouched: ' + target.name)
                # Completed models require their matching verification receipt.
                try:
                    ready = json.loads(receipt.read_text(encoding='utf-8-sig'))
                except (OSError, ValueError):
                    ready = {}
                if ready.get('model_sha256') != entry['sha256']:
                    from app.model_downloads import digest
                    report('verifying')
                    if digest(target) != entry['sha256']:
                        raise RuntimeError('Existing checksum differs; left untouched: ' + target.name)
            else:
                url = 'https://huggingface.co/' + manifest['repository'] + '/resolve/' + manifest['revision'] + '/' + entry['name']
                download_file(url, target, entry['size'], entry['sha256'], rate, report=report)
            with target.open('rb') as stream:
                if stream.read(4) != b'GGUF':
                    raise RuntimeError('Expected a GGUF header; file left untouched.')
            # Model documentation stays beside the weights; it is never executed.
            card_url = 'https://huggingface.co/' + manifest['repository'] + '/resolve/' + manifest['revision'] + '/README.md'
            with urllib.request.urlopen(card_url, timeout=30) as response:
                card = response.read(1_000_001)
            if len(card) > 1_000_000:
                raise RuntimeError('Model card exceeds the documentation size limit.')
            (target.parent / 'MODEL-CARD.md').write_bytes(card)
            (target.parent / 'SOURCE.txt').write_text(manifest['source'] + '\n' + manifest['license'] + '\n', encoding='utf-8')
            receipt.parent.mkdir(parents=True, exist_ok=True)
            temporary = receipt.with_suffix('.tmp')
            temporary.write_text(json.dumps({'model_sha256': entry['sha256'], 'verified_at': time.time(),
                'path': str(target)}, indent=2) + '\n', encoding='utf-8')
            temporary.replace(receipt)
            report('installed', received_file_bytes=entry['size'])
            print('Installed and SHA-256 verified: ' + str(target), flush=True)
    except BaseException as error:
        report('failed', error=str(error) or type(error).__name__)
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--provider', choices=PROVIDERS, default='nemo-chat')
    parser.add_argument('--directory', type=Path)
    parser.add_argument('--wait', action='store_true', help='Wait for other model downloads without using bandwidth.')
    args = parser.parse_args()
    install(args.provider, args.directory, args.wait)
