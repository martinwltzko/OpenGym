"""Shared grouping and safe folder dissolution through the real HTTP API."""
import json
import time
import uuid
from pathlib import Path
from PIL import Image
import requests

ROOT=Path(__file__).resolve().parent.parent
BASE='http://127.0.0.1:7861/api/'
http=requests.Session();http.trust_env=False
def call(path,data=None):
    r=http.get(BASE+path,timeout=20) if data is None else http.post(BASE+path,json=data,timeout=20)
    r.raise_for_status();return r.json()
deadline=time.monotonic()+90
while True:
    try:
        before=call('gallery');break
    except requests.RequestException:
        if time.monotonic()>deadline:raise
        time.sleep(1)
files=[];group=None
try:
    for color in ('#d2b3e8','#a4d2c3','#f1bc91'):
        path=ROOT/'outputs'/'MOSS'/('gallery-check-'+uuid.uuid4().hex+'.png')
        Image.new('RGB',(64,64),color).save(path)
        path.with_suffix('.meta').write_text(json.dumps({'parameters':{'prompt':'Temporary gallery verification fixture'}}))
        files.append(path)
    ids=['MOSS/'+p.name for p in files]
    group=call('gallery/group',{'image':ids[0],'target_image':ids[1]})['id']
    call('gallery/group',{'image':ids[2],'target_group':group})
    call('gallery/group/rename',{'id':group,'name':'API-Gruppentest'})
    root=call('gallery');folder=next(i for i in root['items'] if i.get('group_id')==group)
    assert folder['count']==3
    assert all(i['id'] not in ids for i in root['items'])
    assert len(call('gallery?group='+group)['items'])==3
    # A separate client sees exactly the same group.
    phone=requests.Session();phone.trust_env=False
    assert phone.get(BASE+'gallery?group='+group,timeout=20).json()['group']['name']=='API-Gruppentest'
    call('gallery/group/dissolve',{'id':group});group=None
    assert all(p.is_file() and p.with_suffix('.meta').is_file() for p in files)
    root=call('gallery');assert set(ids).issubset({i['id'] for i in root['items']})
    call('gallery/delete',{'image':ids[0]})
    assert not files[0].exists() and not files[0].with_suffix('.meta').exists()
    result={'passed':True,'shared':True,'dissolve_preserves_all_files':True,'delete_removes_selected_image_and_meta':True}
    (ROOT/'inference'/'MOSS'/'logs'/'gallery-groups-check.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
finally:
    if group:call('gallery/group/dissolve',{'id':group})
    for p in files:
        p.unlink(missing_ok=True);p.with_suffix('.meta').unlink(missing_ok=True)
