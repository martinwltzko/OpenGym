"""Pinned, portable Colibri release and optional Laya checkpoint. Never fetch DeepSeek."""
import argparse
import hashlib
import json
import os
import socket
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
PACKAGE=ROOT/'inference/Colibri'
VERSION='v2.0.0'
ARCHIVES={
    'windows-x86_64':('fdb8ea2fad7dcfe44d9d37bfb3e444f1299207f268ab499719f98bd772397d79',11019675),
    'windows-x86_64-cuda':('e0f7f4ad339909a9ef5dfc3bda6afe46757d3358d8a2d446e460ce14a1f7dc3a',3549786),
}


def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def fetch(url,target,size,sha=None,rate=625000):
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.is_file() and target.stat().st_size==size and (not sha or digest(target)==sha):return
    # A corrupt completed weight is never overwritten or deleted without user action.
    if target.exists():raise RuntimeError('Vorhandene Datei stimmt nicht mit dem Manifest überein: '+str(target))
    partial=target.with_name(target.name+'.part')
    result=subprocess.run(['curl.exe','--fail','--location','--retry','5','--retry-all-errors','--retry-delay','3',
        '--continue-at','-','--limit-rate',str(rate),'--silent','--show-error','--output',str(partial),url],
        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if result.returncode:raise RuntimeError('Download fehlgeschlagen: '+target.name)
    if partial.stat().st_size!=size or (sha and digest(partial)!=sha):raise RuntimeError('Prüfsumme oder Dateigröße falsch: '+target.name)
    partial.replace(target)
    print('Verified '+target.name,flush=True)


def runtime(rate=625000):
    if os.name!='nt':raise RuntimeError('Dieser Installer stellt die Windows-x64-Runtime bereit.')
    receipt=PACKAGE/'runtime-ready.json'
    expected={'version':VERSION,'archives':{key:value[0] for key,value in ARCHIVES.items()}}
    binaries=['coli','deepseek_v4.exe','laya.exe','coli_cuda.dll']
    if receipt.is_file() and json.loads(receipt.read_text(encoding='utf-8'))==expected and all((PACKAGE/'runtime'/name).is_file() for name in binaries):return
    archives=[]
    for name,(sha,size) in ARCHIVES.items():
        filename='colibri-'+VERSION+'-'+name+'.zip';archive=PACKAGE/'cache'/filename
        fetch('https://github.com/JustVugg/colibri/releases/download/'+VERSION+'/'+filename,archive,size,sha,rate)
        archives.append(archive)
    destination=(PACKAGE/'runtime').resolve();destination.mkdir(parents=True,exist_ok=True)
    # Validate both official release archives before overlaying their matching components.
    for archive in archives:
        with zipfile.ZipFile(archive) as bundle:
            for item in bundle.infolist():
                if not (destination/item.filename).resolve().is_relative_to(destination) or (item.external_attr>>16)&0o170000==0o120000:
                    raise RuntimeError('Ungültiger Runtime-Archivpfad.')
    for archive in archives:
        with zipfile.ZipFile(archive) as bundle:bundle.extractall(destination)
    if not all((destination/name).is_file() for name in binaries):raise RuntimeError('Colibri-Runtime unvollständig.')
    receipt.write_text(json.dumps(expected,indent=2)+'\n',encoding='utf-8')


def laya(rate=625000):
    manifest=json.loads((PACKAGE/'laya-manifest.json').read_text(encoding='utf-8'))
    for item in sorted(manifest['files'],key=lambda item:item['size']):
        url='https://huggingface.co/'+manifest['repo']+'/resolve/'+manifest['revision']+'/'+item['path']
        fetch(url,ROOT/'models/Laya'/item['path'],item['size'],item.get('sha256'),rate)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target',choices=('runtime','laya'),default='runtime')
    parser.add_argument('--rate',type=int,default=625000,help='Total bytes/second; default 5 Mbit/s')
    args=parser.parse_args()
    if not 10000<=args.rate<=8000000:parser.error('rate must be 10,000–8,000,000 bytes/second')
    # Share OpenGym's sequential installer gate. External downloads are not touched.
    with socket.socket() as gate:
        try:gate.bind(('127.0.0.1',8877))
        except OSError:sys.exit('Ein anderer OpenGym-Download läuft. Bitte danach erneut versuchen.')
        runtime(args.rate)
        if args.target=='laya':laya(args.rate)
