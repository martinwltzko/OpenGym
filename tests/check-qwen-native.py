"""Explicit short editing check against the running studio and root model library."""
import json
import time
from pathlib import Path
import requests
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
session=requests.Session();session.trust_env=False
base='http://127.0.0.1:7861/api/'
def call(route,data=None):
    response=session.get(base+route,timeout=20) if data is None else session.post(base+route,json=data,timeout=30)
    response.raise_for_status();return response.json()
assert not call('state')['job']['active'],'A user job is active.'
source=next(item['source'] for item in call('gallery')['items'] if item['model']=='MOSS')
job=call('edit',{'images':[source],'prompt':'Make the teapot cobalt blue. Preserve the plant and composition.',
    'size':'Preview \u00b7 768','steps':10,'seed':58321,'randomize':False,'model':'qwen-image'})
identity=job.get('submission',job)['id'];deadline=time.monotonic()+1200;last='';preview=False
while time.monotonic()<deadline:
    state=call('state')['job'];assert state['id']==identity
    if last!=state['description']:last=state['description'];print(last,flush=True)
    preview=preview or bool(state.get('preview'))
    if not state['active']:break
    time.sleep(2)
assert not state['active'] and state['phase']=='completed',state['description']
file=state['results']['Qwen Image']['images'][0]
path=ROOT/'outputs/Qwen-Image'/Path(file).name
with Image.open(path) as image:assert image.width>=512 and image.height>=512
assert path.with_suffix('.meta').is_file()
record={'file':str(path.relative_to(ROOT)),'steps':10,'preview_seen':preview,'result':state['phase']}
(ROOT/'data/logs/qwen-native-check.json').write_text(json.dumps(record,indent=2))
print(json.dumps(record),flush=True)
