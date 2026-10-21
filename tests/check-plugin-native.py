"""Explicit real TTS plugin check with a short, disposable dialogue export."""
import io
import json
import time
import uuid
import wave
import zipfile
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parents[1]
session=requests.Session();session.trust_env=False
url='http://127.0.0.1:7861/api/'
def call(route,data=None):
    response=session.get(url+route,timeout=20) if data is None else session.post(url+route,json=data,timeout=30)
    response.raise_for_status();return response.json()
assert not call('state')['job']['active'],'A user job is active.'
call('settings/plugins/toggle',{'id':'tts-dialogue','enabled':True})
csv=('Database,DialogueDatabase\n---Actors---\nName,Description\nOpenGym,\n---Conversations---\nConversation 1,Plugin check\nentrytag,Actor,Description,Dialogue Text\nOpenGym_1_1,OpenGym,,Hallo. Dies ist Test '+uuid.uuid4().hex[:4]+'.\n').encode()
response=session.post(url+'plugins/tts-dialogue/upload',files={'file':('OpenGym-Plugin-Test.csv',csv,'text/csv')},timeout=20);response.raise_for_status()
upload=response.json()
request={'import':upload['import'],'model':'qwen-tts','language':'German','actors':{'OpenGym':{'mode':'preset','speaker':'Ryan'}},'replacements':{}}
assert call('plugins/tts-dialogue/plan',request)['to_generate']==1
job=call('plugins/tts-dialogue/generate',request);identity=job['id'];deadline=time.monotonic()+600;last=''
while time.monotonic()<deadline:
    state=call('state')['job'];assert state['id']==identity
    if last!=state['description']:last=state['description'];print(last,flush=True)
    if not state['active']:break
    time.sleep(2)
assert state['phase']=='completed',state['description']
assert state['items'][0]['status']=='completed'
assert call('plugins/tts-dialogue/plan',request)['reused']==1
record=call('plugins/tts-dialogue/history',{})['items'][0]
response=session.get(url+'plugins/tts-dialogue/download/'+record['id'],timeout=30);response.raise_for_status()
with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
    assert 'manifest.csv' in archive.namelist() and 'manual_lines.csv' in archive.namelist()
    name=next(name for name in archive.namelist() if name.endswith('.wav'))
    with wave.open(io.BytesIO(archive.read(name)),'rb') as stream:assert stream.getnframes()>100
(ROOT/'data/logs/plugin-native-check.json').write_text(json.dumps({'batch':record['id'],'status':record['status'],'reuse_verified':True,'zip_bytes':len(response.content),'wav':record['results'][0]['file']},indent=2))
print('Plugin TTS, reuse and ZIP export passed.',flush=True)
