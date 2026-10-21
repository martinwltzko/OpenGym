"""Explicit short GPU smoke check of the bundled canonical MOSS source."""
import json
import time
from pathlib import Path
import requests
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
session=requests.Session();session.trust_env=False
url='http://127.0.0.1:7861/api/'
def get(route):
    result=session.get(url+route,timeout=20);result.raise_for_status();return result.json()
if get('state')['job']['active']:raise RuntimeError('A user job is active.')
response=session.post(url+'generate',json={'prompt':'A red ceramic teapot beside a green plant, soft window light.',
    'size':'Draft \u00b7 512','ratio':'1:1','steps':2,'cfg':3,'randomize':False,'seed':4291,'count':1,'negative':'',
    'memory':'Low memory \u00b7 recommended for 12 GB','model':'moss-sft'},timeout=30)
response.raise_for_status();identity=response.json()['id'];deadline=time.monotonic()+900;description='';preview=False
while time.monotonic()<deadline:
    state=get('state')['job']
    if state['id']!=identity:raise RuntimeError('The smoke-check job was replaced.')
    if state['description']!=description:description=state['description'];print(description,flush=True)
    preview=preview or bool(state.get('preview'))
    if not state['active']:break
    time.sleep(2)
else:raise RuntimeError('MOSS smoke check timed out.')
assert state['phase']=='completed',state['description']
file=next(name for name in state['results']['MOSS']['images'])
path=ROOT/'outputs/MOSS'/Path(file).name
with Image.open(path) as image:
    assert image.size==(512,512);assert max(high-low for low,high in image.getextrema())>0
assert path.with_suffix('.meta').is_file()
record={'file':str(path.relative_to(ROOT)),'preview_seen':preview,'steps':2,'result':state['phase']}
(ROOT/'data/logs/moss-native-check.json').write_text(json.dumps(record,indent=2))
print(json.dumps(record),flush=True)
