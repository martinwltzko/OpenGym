"""Pinned sources, resumable verified weights, private runtimes, aggregate 8 MB/s limit."""
import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tarfile
import time
from pathlib import Path
from urllib.parse import quote
import requests

from auth import token

ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[1]
sys.path.insert(0,str(PROJECT))
from app.model_files import installation_manifest
LOGS=ROOT/'logs';CACHE=ROOT/'cache'
for directory in (LOGS,CACHE):directory.mkdir(parents=True,exist_ok=True)
SESSION=requests.Session();SESSION.trust_env=False
SESSION.proxies={'http':'http://127.0.0.1:8877','https':'http://127.0.0.1:8877'}
STATE={};LAST=0


def state(**changes):
    STATE.update(changes,updated_at=time.time())
    temporary=LOGS/'installation-state.tmp';temporary.write_text(json.dumps(STATE,ensure_ascii=False,indent=2),encoding='utf-8')
    for retry in range(5):
        try:temporary.replace(LOGS/'installation-state.json');break
        except PermissionError:time.sleep(.05*(retry+1))


def headers():
    value=token()
    return {'Authorization':'Bearer '+value} if value else {}


def metadata(url):
    response=SESSION.get(url,headers=headers() if url.startswith('https://huggingface.co/') else {},timeout=60)
    response.raise_for_status();return response.json()


def fetch(url,path,expected=None,digest=None,authenticated=False):
    global LAST
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if path.is_file() and (expected is None or path.stat().st_size==expected):
        if not digest or hashlib.file_digest(path.open('rb'),'sha256').hexdigest()==digest:return
    partial=path.with_name(path.name+'.part')
    for attempt in range(12):
        offset=partial.stat().st_size if partial.exists() else 0
        request_headers={'Accept-Encoding':'identity','Range':f'bytes={offset}-'}
        if authenticated:request_headers.update(headers())
        try:
            response=SESSION.get(url,headers=request_headers,stream=True,timeout=(30,120))
            if response.status_code in (401,403):
                response.close();raise PermissionError('Modellzugang nicht freigegeben: '+url.split('/resolve/')[0])
            if response.status_code==416 and expected==offset:
                response.close()
            else:
                response.raise_for_status()
                resumed=response.status_code==206
                if resumed and not response.headers.get('Content-Range','').startswith(f'bytes {offset}-'):
                    raise RuntimeError('Unexpected resume position')
                if not resumed:offset=0
                with response,partial.open('ab' if resumed else 'wb') as output:
                    for chunk in response.iter_content(131072):
                        if not chunk:continue
                        output.write(chunk);offset+=len(chunk)
                        if time.monotonic()-LAST>3:
                            output.flush();state(file=path.name,file_bytes=offset,file_total=expected or 0)
                            LAST=time.monotonic()
                if expected and offset!=expected:raise OSError('Incomplete download')
            if digest:
                with partial.open('rb') as data:actual=hashlib.file_digest(data,'sha256').hexdigest()
                if actual!=digest:
                    partial.unlink();raise OSError('Checksum mismatch; downloading again')
            partial.replace(path);return
        except (requests.RequestException,OSError) as error:
            if isinstance(error,PermissionError) or attempt==11:raise
            print(f'Resume {path.name}: {type(error).__name__}',flush=True);time.sleep(min(20,2**min(attempt+1,4)))


def source(package,repo):
    destination=ROOT/package/'source';manifest=ROOT/package/'source-lock.json'
    if manifest.is_file() and (destination/'pyproject.toml').is_file():return destination
    lock=json.loads(manifest.read_text()) if manifest.is_file() else None
    sha=lock['revision'] if lock else metadata('https://api.github.com/repos/'+repo+'/commits/main')['sha']
    archive=CACHE/(package+'-'+sha+'.tar.gz')
    state(stage='source',provider=package,description='Lade offiziellen Inferenzcode')
    fetch('https://codeload.github.com/'+repo+'/tar.gz/'+sha,archive,digest=lock['archive_sha256'] if lock else None)
    destination.mkdir(parents=True,exist_ok=True)
    with tarfile.open(archive) as tar:
        for member in tar:
            pieces=Path(member.name).parts[1:]
            if not pieces:continue
            target=destination.joinpath(*pieces).resolve()
            if not target.is_relative_to(destination.resolve()):raise RuntimeError('Unsafe archive path')
            if member.isdir():target.mkdir(parents=True,exist_ok=True)
            elif member.isfile():
                target.parent.mkdir(parents=True,exist_ok=True)
                with tar.extractfile(member) as original,target.open('wb') as output:shutil.copyfileobj(original,output)
    manifest.write_text(json.dumps({'repo':repo,'revision':sha,'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest()},indent=2))
    return destination


def weights(package,repo,directory):
    directory=Path(directory);manifest=installation_manifest(directory);manifest.parent.mkdir(parents=True,exist_ok=True)
    if manifest.is_file() and json.loads(manifest.read_text()).get('verified'):return
    info=metadata('https://huggingface.co/api/models/'+repo+'?blobs=true')
    files=[f for f in info['siblings'] if not f['rfilename'].endswith(('.png','.gitattributes'))]
    revision=info['sha'];total=sum(f['size'] for f in files)
    print(f'{repo}: {total/1e9:.2f} GB, {revision}',flush=True)
    state(stage='weights',provider=package,repo=repo,description='Lade und prÃ¼fe Modellgewichte',model_total=total)
    records=[]
    for file in files:
        name=file['rfilename'];path=directory/name
        if not path.resolve().is_relative_to(directory.resolve()):raise RuntimeError('Unsafe model path')
        digest=(file.get('lfs') or {}).get('sha256')
        fetch('https://huggingface.co/'+repo+'/resolve/'+revision+'/'+quote(name,safe='/'),path,file['size'],digest,True)
        records.append({'path':name,'bytes':file['size'],'sha256':digest})
    manifest.write_text(json.dumps({'repo':repo,'revision':revision,'files':records,'verified':True},indent=2),encoding='utf-8')


def run(args,env):
    command=[str(PROJECT/'inference/MOSS'/'tools'/'uv.exe'),'pip','install','--python',str(args[0]),'--break-system-packages','--link-mode','hardlink',*map(str,args[1:])]
    result=subprocess.run(command,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:raise RuntimeError('Private package installation failed; see Audio/logs/install.log')


def runtime(package,source_dir):
    folder=ROOT/package;python=folder/'runtime'/'python.exe';ready=folder/'runtime-ready.json'
    if ready.is_file():return
    if not python.is_file():
        base=next(p for p in (PROJECT/'inference/MOSS'/'runtime').glob('cpython-3.12.*-windows-x86_64-none') if not p.is_symlink())
        shutil.copytree(base,python.parent,ignore=shutil.ignore_patterns('site-packages','__pycache__','Scripts'),dirs_exist_ok=True)
    env=os.environ.copy();env.update(HTTPS_PROXY='http://127.0.0.1:8877',HTTP_PROXY='http://127.0.0.1:8877',ALL_PROXY='http://127.0.0.1:8877',NO_PROXY='127.0.0.1,localhost',
        UV_CACHE_DIR=str(CACHE/'uv'),UV_CONCURRENT_DOWNLOADS='1',UV_HTTP_TIMEOUT='180',UV_NO_PROGRESS='1',PYTHONUTF8='1',PYTHONNOUSERSITE='1',
        TEMP=str(CACHE),TMP=str(CACHE),HF_HUB_DISABLE_XET='1')
    state(stage='runtime',provider=package,description='Installiere private Python- und CUDA-Umgebung',file='',file_bytes=0,file_total=0)
    run([python,'torch==2.7.1+cu128','torchaudio==2.7.1+cu128','--index-url','https://download.pytorch.org/whl/cu128'],env)
    if package=='ACE-Step':
        requirements=['transformers==4.57.6','diffusers>=0.37.0','soundfile>=0.13.1','loguru>=0.7.3','einops>=0.8.2',
            'accelerate>=1.12.0','scipy','matplotlib','numba>=0.63.1','vector-quantize-pytorch>=1.27.15','toml','peft>=0.18.0',
            'pytorch-wavelets','PyWavelets','safetensors','sentencepiece','protobuf','gradio==6.2.0','diskcache','hatchling']
    else:requirements=['einops>=0.8.2','einops-exts>=0.0.4','numpy>=2.2.6','packaging>=26.0','safetensors>=0.7.0',
            'tqdm>=4.67.3','huggingface-hub>=1.7.1','transformers>=5.8.0','soundfile>=0.13.1','hatchling']
    run([python,*requirements],env);run([python,'--no-deps',source_dir],env)
    ready.write_text(json.dumps({'python':str(python.relative_to(PROJECT)),'created_at':time.time()},indent=2))
    subprocess.run([str(PROJECT/'inference/MOSS'/'tools'/'uv.exe'),'pip','freeze','--python',str(python)],env=env,
        stdout=(folder/'requirements.lock.txt').open('w'),check=True,creationflags=subprocess.CREATE_NO_WINDOW)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--medium',action='store_true')
    parser.add_argument('--target',choices=['ace-step','small-sfx','small-music','medium'])
    args=parser.parse_args()
    # Exclusive binding prevents concurrent installers from exceeding the aggregate budget.
    sock=socket.socket()
    try:sock.bind(('127.0.0.1',8877))
    except OSError:raise RuntimeError('Ein anderer Installer lÃ¤uft bereits. Bitte dessen Ende abwarten.')
    finally:sock.close()
    proxy_log=(LOGS/'download-proxy.log').open('w')
    proxy=subprocess.Popen([sys.executable,'-s','-u',str(PROJECT/'inference/MOSS'/'download_proxy.py')],stdout=proxy_log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        for _ in range(100):
            if proxy.poll() is not None:raise RuntimeError('Download-Limiter konnte nicht starten.')
            try:
                with socket.create_connection(('127.0.0.1',8877),timeout=.2):break
            except OSError:time.sleep(.1)
        state(stage='starting',limit_MBps=8,description='Download-Limit 8 MB/s ist aktiv')
        if args.target in (None,'ace-step'):
            ace=source('ACE-Step','ace-step/ACE-Step-1.5')
            weights('ACE-Step','ACE-Step/Ace-Step1.5',PROJECT/'models/ACE-Step')
            runtime('ACE-Step',ace)
        if args.target=='ace-step':
            state(stage='ready',description='ACE-Step ist installiert');return
        stable=source('Stable-Audio','Stability-AI/stable-audio-3')
        variants=[args.target] if args.target else ['small-sfx','small-music']+(['medium'] if args.medium else [])
        unavailable=[]
        for variant in variants:
            try:weights('Stable-Audio','stabilityai/stable-audio-3-'+variant,PROJECT/'models/Stable-Audio'/variant)
            except PermissionError:unavailable.append(variant);print('Zugang fehlt: '+variant,flush=True)
        runtime('Stable-Audio',stable)
        state(stage='ready' if not unavailable else 'access_required',description='Installation abgeschlossen' if not unavailable else 'Hugging-Face-Freigabe fehlt fÃ¼r: '+', '.join(unavailable),unavailable=unavailable)
        print('Audio installation finished.',flush=True)
    except BaseException as error:
        state(stage='failed',description=str(error));raise
    finally:
        proxy.terminate()
        try:proxy.wait(timeout=10)
        except subprocess.TimeoutExpired:proxy.kill()
        proxy_log.close()


if __name__=='__main__':main()
