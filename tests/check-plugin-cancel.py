"""Import a real user-provided export, submit it, then cancel after two seconds."""
import argparse
import json
import time
from pathlib import Path
import requests

parser=argparse.ArgumentParser();parser.add_argument('source');args=parser.parse_args()
ROOT=Path(__file__).resolve().parents[1]
session=requests.Session();session.trust_env=False
base='http://127.0.0.1:7861/api/'
def call(route,data=None):
    result=session.get(base+route,timeout=20) if data is None else session.post(base+route,json=data,timeout=30)
    result.raise_for_status();return result.json()
if call('state')['job']['active']:raise RuntimeError('A user job is active; do not interrupt it.')
source=Path(args.source)
with source.open('rb') as stream:
    result=session.post(base+'plugins/tts-dialogue/upload',files={'file':(source.name,stream,'text/csv')},timeout=30)
result.raise_for_status();imported=result.json();preview=imported['preview']
data={'import':imported['import'],'model':'qwen-tts','language':'German',
      'actors':{actor['id']:{'mode':'preset','speaker':'Ryan'} for actor in preview['actors']},
      'replacements':{variable['token']:['Test'] for variable in preview['variables']}}
plan=call('plugins/tts-dialogue/plan',data)
submitted=call('plugins/tts-dialogue/generate',data);identity=submitted['id']
time.sleep(2)
call('cancel',{'id':identity})
deadline=time.monotonic()+40
while time.monotonic()<deadline:
    state=call('state')['job']
    if not state['active']:break
    time.sleep(.4)
assert state['id']==identity and state['phase']=='cancelled',state
assert len(state['items'])==plan['total']
assert all(item['status'] in ('cancelled','completed','reused') for item in state['items'])
history=call('plugins/tts-dialogue/history',{})['items']
record=next(row for row in history if row['import']==imported['import'])
assert record['status']=='cancelled',record['status']
report={'source':source.name,'actors':len(preview['actors']),'entries':preview['summary']['entries'],
        'variables':len(preview['variables']),'plan':plan,'phase':state['phase'],
        'generated_before_cancel':len(record['results']),'import':imported['import'],'individual_queue_entries':len(state['items'])}
(ROOT/'data/logs/plugin-user-cancel-check.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report),flush=True)
