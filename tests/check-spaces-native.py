"""Real media API round trip, using only disposable copies of a generated test WAV."""
import json
import shutil
import uuid
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parents[1]
session=requests.Session();session.trust_env=False
base='http://127.0.0.1:7861/api/'
def call(route,data=None):
    result=session.get(base+route,timeout=20) if data is None else session.post(base+route,json=data,timeout=20)
    result.raise_for_status();return result.json()
original=next((ROOT/'outputs/ACE-Step').glob('*.wav'))
before=set((ROOT/'outputs/ACE-Step').glob('*'));identities=[];group=None
try:
    for letter in ('a','b'):
        path=original.parent/('spaces-check-'+uuid.uuid4().hex+'-'+letter+'.wav')
        shutil.copyfile(original,path);shutil.copyfile(original.with_suffix('.meta'),path.with_suffix('.meta'))
        identities.append('ACE-Step/'+path.name)
    group=call('gallery/group',{'image':identities[0],'target_image':identities[1]})['id']
    assert any(row.get('group_id')==group and row['count']==2 for row in call('spaces?kind=music')['items'])
    assert len(call('spaces?kind=music&group='+group)['items'])==2
    call('gallery/group/rename',{'id':group,'name':'Audio API Check'})
    call('gallery/group/dissolve',{'id':group});group=None
    assert all((ROOT/'outputs'/identity).is_file() for identity in identities)
    call('gallery/delete',{'image':identities.pop()})
    assert all(path.exists() for path in before)
    print('Audio grouping, rename, dissolve and selective deletion passed.')
finally:
    if group:call('gallery/group/dissolve',{'id':group})
    for identity in identities:call('gallery/delete',{'image':identity})
