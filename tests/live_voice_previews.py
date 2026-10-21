"""Generate and verify every allowed language for every existing voice contact."""
import json
import time
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parent.parent
http=requests.Session();http.trust_env=False
BASE='http://127.0.0.1:7861/api/'
def call(path,data=None):
    r=http.get(BASE+path,timeout=30) if data is None else http.post(BASE+path,json=data,timeout=30)
    r.raise_for_status();return r.json()
deadline=time.monotonic()+90
while True:
    try:before=call('voice/contacts');break
    except requests.RequestException:
        if time.monotonic()>deadline:raise
        time.sleep(1)
report=call('voice/previews',{})
print(json.dumps({'missing':report['missing'],'contacts':len(before['items'])}),flush=True)
last='';deadline=time.monotonic()+7200
while time.monotonic()<deadline:
    state=call('state')['job']
    data=call('voice/contacts')['items']
    count=sum(len(c['previews']) for c in data)
    status=f"{count}/{sum(len(c['languages']) for c in data)} Â· {state['description']}"
    if status!=last:print(status,flush=True);last=status
    if not state['active']:
        assert all(len(c['previews'])==len(c['languages']) for c in data),data
        for contact in data:
            for language,preview in contact['previews'].items():
                response=http.get('http://127.0.0.1:7861'+preview['url'],headers={'Range':'bytes=0-63'},timeout=15)
                assert response.status_code==206
                assert preview['duration']>0
        result={'passed':True,'contacts':len(data),'previews':count,'all_languages_ready':True,
            'per_contact':{c['name']:list(c['previews']) for c in data}}
        (ROOT/'inference'/'TTS'/'logs'/'language-previews-check.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(result,ensure_ascii=False),flush=True)
        break
    time.sleep(2)
else:raise RuntimeError('Voice preview generation timed out')
