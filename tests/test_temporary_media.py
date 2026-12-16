"""Temporary media uses synthetic image/audio bytes and never enters persistent storage."""
import base64
import io
import json
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from app.chat import ChatService
from app.chat_requests import ConversationRequests
from app.jobs import StudioJobs
from app.temporary_media import TemporaryMedia


def wav(seconds=.1):
    raw=io.BytesIO()
    with wave.open(raw,'wb') as stream:
        stream.setparams((1,2,1000,0,'NONE','not compressed'))
        stream.writeframes(b'\0\0'*round(1000*seconds))
    return raw.getvalue()


class TemporaryMediaTests(unittest.TestCase):
    def test_media_is_scoped_deleted_and_not_restored(self):
        store=TemporaryMedia();first='a'*32;second='b'*32;token='c'*32
        store.put(first,token,b'first','png',{'prompt':'private'})
        store.put(second,token,b'second','wav',{})
        self.assertEqual(store.get(first,token+'.png'),(b'first','image/png'))
        self.assertIn(b'private',store.get(first,token+'.meta')[0])
        for identity,name in ((first,'../secret.png'),('../secret',token+'.png'),(second,token+'.png')):
            with self.assertRaises(KeyError):store.get(identity,name)
        store.remove(first)
        with self.assertRaises(KeyError):store.get(first,token+'.png')
        self.assertEqual(store.get(second,token+'.wav')[0],b'second')
        self.assertEqual(TemporaryMedia().items,{})

    @patch('app.chat_voice.contact',return_value={'id':'preset-Ryan','name':'Fixture','mode':'preset','speaker':'Ryan'})
    def test_temporary_chat_generates_both_media_without_files_or_gallery_entries(self,_contact):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);jobs=StudioJobs(root/'jobs.json')
            audio=wav();buffer=io.BytesIO();Image.new('RGB',(2,2),'blue').save(buffer,format='PNG');image=buffer.getvalue()
            calls=[]
            def voice_generate(request,job):
                self.assertTrue(request['temporary']);calls.append('voice')
                return {'clips':[{'data':base64.b64encode(audio).decode(),'metadata':{'duration':.1,'waveform':[.1]}}]}
            def image_generate(request,progress,owner):
                calls.append('image');return [image],None,'Ready'
            engine=SimpleNamespace(installed=lambda:True,unload=lambda:None)
            picture=SimpleNamespace(installed=lambda:True,unload=lambda:None,validate=lambda request:None,generate_temporary=image_generate)
            voice=SimpleNamespace(installed=lambda:True,unload=lambda:None,supports_temporary_voice=True,generate=voice_generate)
            models=SimpleNamespace(snapshot=lambda:{'defaults':{'orchestration':'helper','text_to_image':'image','speech':'tts'}},
                spec=lambda role,identity:{'id':identity,'adapter':'qwen_tts' if role=='speech' else 'llama_cpp'},
                engine=lambda role,identity:voice if role=='speech' else picture if role=='text_to_image' else engine)
            chat=ChatService(jobs,lambda:None,root,engine)
            requests=ConversationRequests(chat,models,lambda engine:None);chat.requests=requests
            identity=chat.new(True)['current'];conversation=chat.conversations[identity]
            conversation['title']='TEMPORARY_TITLE_SECRET'
            requests.configure(identity,{'enabled':True,'instruct_model':'helper','image_model':'image','image_quality':'draft',
                'voice_enabled':True,'voice_contact':'preset-Ryan','voice_model':'tts'})
            requests.tasks.plan_image=lambda *args:[{'type':'image','prompt':'TEMPORARY_IMAGE_SECRET'}]
            requests.tasks.plan_voice=lambda *args:[{'type':'voice','text':'TEMPORARY_VOICE_SECRET','instruct':'Calm and quiet','language':'English'}]
            answer={'role':'assistant','content':'TEMPORARY_REPLY_SECRET'};conversation['messages'].append(answer)
            gate=threading.Event();jobs.start('fixture','busy',0,lambda job:gate.wait(3),lambda:None)
            requests.after_reply(identity,'Draw a picture and send a voice note.',answer,SimpleNamespace(check=lambda:None))
            self.assertEqual(len(jobs.snapshot()['queue']),2)
            self.assertTrue(all(item['prompt']=='[Temporärer Chat]' for item in jobs.snapshot()['queue']))
            gate.set();deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                if jobs.thread:jobs.thread.join(.05)
                if not jobs.snapshot()['active']:break
            self.assertEqual(jobs.snapshot()['phase'],'completed')
            self.assertEqual(calls,['image','voice'])
            self.assertEqual([item['status'] for item in answer['requests']],['complete','complete'])
            for item,extension,raw in zip(answer['requests'],('png','wav'),(image,audio)):
                self.assertEqual(chat.temporary_media.get(identity,item['id']+'.'+extension)[0],raw)
                self.assertIn('/chat/temporary-media/'+identity+'/',item['url'])
                self.assertNotIn('asset',item)
            self.assertNotIn(identity,chat.store.load())
            self.assertFalse(list(chat.directory.glob('*.png')));self.assertFalse(list(chat.directory.glob('*.wav')))
            for path in root.rglob('*'):
                if path.is_file():self.assertNotIn(b'TEMPORARY_',path.read_bytes(),str(path))
            self.assertFalse((root/'outputs/MOSS').exists());self.assertFalse((root/'outputs/TTS').exists())
            chat.delete(identity)
            self.assertEqual(chat.temporary_media.items,{})
            restored=ChatService(jobs,lambda:None,root,engine)
            self.assertNotIn(identity,restored.conversations)
