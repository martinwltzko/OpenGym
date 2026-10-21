"""Explicit GPU integration check; run after installation, never during unit discovery."""
import argparse
import json
import struct
import time
import wave
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--model',choices=['ace-step','stable-small-sfx','stable-small-music'],required=True)
parser.add_argument('--planner',action='store_true')
args=parser.parse_args()
session=requests.Session();session.trust_env=False
url='http://127.0.0.1:7861/api/'

def get(route):
    response=session.get(url+route,timeout=20);response.raise_for_status();return response.json()


def main():
    if get('state')['job']['active']:
        raise RuntimeError('A user job is active. Do not interrupt it for this check.')
    sfx=args.model=='stable-small-sfx'
    duration=3 if sfx else 10
    prompt='Rain falling on leaves, gentle wind, natural outdoor ambience, no voices' if sfx else 'Instrumental warm jazz piano with soft brushed drums and acoustic bass, relaxed, clear recording'
    request={'mode':'sound_effects' if sfx else 'music','model':args.model,'prompt':prompt,'duration':duration,
        'randomize':False,'seed':73421,'instrumental':True,'planner':args.planner,'bpm':100}
    response=session.post(url+'audio/generate',json=request,timeout=30);response.raise_for_status()
    identity=response.json()['id'];deadline=time.monotonic()+1200;last=''
    while time.monotonic()<deadline:
        job=get('state')['job']
        if job['id']!=identity:raise RuntimeError('Another job replaced this integration check.')
        if job['description']!=last:
            last=job['description'];print(last,flush=True)
        if not job['active']:break
        time.sleep(2)
    else:
        session.post(url+'cancel',json={'id':identity},timeout=20)
        raise RuntimeError('Audio check timed out; cancellation requested.')
    if job['phase']!='completed':raise RuntimeError(job['description'])
    wav=next(path for path in job['results'][job['model']]['files'] if path.endswith('.wav'))
    path=ROOT/'outputs'/Path(wav).parent.name/Path(wav).name
    with wave.open(str(path),'rb') as stream:
        rate=stream.getframerate();channels=stream.getnchannels();frames=stream.getnframes()
        data=stream.readframes(frames)
    values=struct.unpack('<'+'h'*(len(data)//2),data)
    peak=max(abs(value) for value in values)
    assert frames/rate>=duration-.1 and channels==2 and peak>1,(frames/rate,channels,peak)
    meta=json.loads(path.with_suffix('.meta').read_text(encoding='utf-8'))
    assert meta['provider']['id']==args.model and meta['parameters']['seed']==73421
    record={'model':args.model,'planner':args.planner,'file':str(path.relative_to(ROOT)),
        'duration':frames/rate,'rate':rate,'channels':channels,'peak_pcm16':peak,'seconds':meta['generation_seconds']}
    (ROOT/'data/logs'/('audio-check-'+args.model+('-planner' if args.planner else '')+'.json')).write_text(json.dumps(record,indent=2),encoding='utf-8')
    print(json.dumps(record),flush=True)


if __name__=='__main__':main()
