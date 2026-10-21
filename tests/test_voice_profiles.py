"""Profile API integration with isolated files/database and a deterministic audio worker."""
import hashlib
import json
import math
import struct
import tempfile
import unittest
import uuid
import wave
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from app.api import router
from app.jobs import StudioJobs


def audio_file(path,frequency=220):
    path.parent.mkdir(parents=True,exist_ok=True)
    with wave.open(str(path),'wb') as audio:
        audio.setparams((1,2,24000,0,'NONE','not compressed'))
        audio.writeframes(b''.join(struct.pack('<h',int(1500*math.sin(i*2*math.pi*frequency/24000))) for i in range(24000*3)))


class Profiles(unittest.TestCase):
    def test_recording_can_create_update_and_assign_a_profile_with_cached_languages(self):
        with tempfile.TemporaryDirectory() as directory,ExitStack() as stack:
            root=Path(directory);outputs=root/'outputs';voices=root/'inference'/'TTS'/'voices'
            reference=root/'inference'/'TTS'/'cache'/'references'/'test.wav';audio_file(reference)
            photo=root/'inference'/'Qwen-Image'/'cache'/'image-previews'/'portrait.png'
            photo.parent.mkdir(parents=True);Image.new('RGB',(32,32),'purple').save(photo)
            silhouette=root/'app'/'web'/'branding'/'voice-reference.png'
            silhouette.parent.mkdir(parents=True);Image.new('RGB',(32,32),'gray').save(silhouette)
            for module,key,value in [('app.api','ROOT',root/'inference'/'MOSS'),('app.api','OUTPUTS',outputs),('app.api','VOICES',voices),
                ('app.voice_contacts','PROJECT',root),('app.voice_contacts','OUTPUTS',outputs),('app.voice_contacts','REGISTRY',root/'data'/'voice-contacts.json'),
                ('app.voice_previews','PROJECT',root),('app.voice_previews','OUTPUTS',outputs)]:
                stack.enter_context(patch(module+'.'+key,value))
            jobs=StudioJobs(root/'jobs.json');calls=[]
            def generate(request,context):
                calls.append(request)
                clips=[]
                for item in request['preview_items']:
                    path=outputs/'TTS'/(uuid.uuid4().hex+'.wav');audio_file(path)
                    metadata=dict(item,duration=3,sample_rate=24000)
                    path.with_suffix('.meta').write_text(json.dumps(metadata))
                    clips.append({'path':str(path),'metadata':metadata})
                return {'path':clips[-1]['path'],'clips':clips}
            def portrait(image,prompt,size,steps,refs,randomize,seed,enqueue,on_complete):
                self.assertTrue(Path(image).is_file())
                path=outputs/'Qwen-Image'/(uuid.uuid4().hex+'.png');path.parent.mkdir(parents=True,exist_ok=True)
                Image.new('RGB',(32,32),'green').save(path);path.with_suffix('.meta').write_text('{}')
                on_complete(path);return {'phase':'completed'}
            studio=SimpleNamespace(jobs=jobs,release_models=lambda:None,
                editor=SimpleNamespace(submit_edit=portrait),
                voice=SimpleNamespace(generate=generate,unload=lambda:None,installed=lambda:True))
            app=FastAPI();app.include_router(router(studio))
            with TestClient(app) as client:
                def post(path,data):
                    response=client.post('/opengym/'+path,json=data)
                    self.assertEqual(response.status_code,200,response.text)
                    return response.json()
                saved=post('voice/profiles',{'name':'Meine Aufnahme','transcript':'Ein kurzer Text.',
                    'reference':reference.name,'avatar':'upload:portrait.png'})
                jobs.thread.join(5);identity=saved['id']
                self.assertFalse(jobs.snapshot()['active'])
                self.assertEqual(len(calls[0]['preview_items']),10)
                profile=next(c for c in client.get('/opengym/voice/contacts').json()['items'] if c['id']==identity)
                self.assertEqual(len(profile['previews']),10)
                self.assertEqual(profile['config']['transcript'],'Ein kurzer Text.')
                self.assertEqual(profile['config']['reference_seconds'],3)
                self.assertEqual(client.get(profile['avatar_url'].replace('/api/','/opengym/')).status_code,200)
                old_fingerprint=json.loads(next((outputs/'TTS').glob('*.meta')).read_text())['preview_fingerprint']
                audio_file(reference,440)
                changed=post('voice/profiles',{'profile':identity,'name':'Meine neue Aufnahme',
                    'transcript':'Ein neuer Text.','reference':reference.name})
                jobs.thread.join(5)
                self.assertEqual(changed['id'],identity)
                self.assertEqual(len(calls),2)
                self.assertTrue(all(r['preview_fingerprint']!=old_fingerprint for r in calls[1]['preview_items']))
                profile=next(c for c in client.get('/opengym/voice/contacts').json()['items'] if c['id']==identity)
                self.assertEqual(len(profile['previews']),10)
                post('voice/contacts/'+identity,{'name':'Umbenannt','languages':['Invented']})
                legacy=client.get('/opengym/voice/clips').json()['profiles']
                self.assertEqual(next(p for p in legacy if p['id']==identity)['name'],'Umbenannt')
                post('voice/contacts/'+identity+'/portrait',{})
                updated=next(c for c in client.get('/opengym/voice/contacts').json()['items'] if c['id']==identity)
                self.assertIn('/Qwen-Image/',updated['avatar_url'])
                self.assertEqual(len(updated['languages']),10)
                post('voice/previews',{'id':identity})
                self.assertEqual(len(calls),2)  # Existing language previews are reused.


if __name__=='__main__':unittest.main()
