"""Voice notes use synthetic conversations, speakers and WAV bytes only."""
import io
import importlib.util
import json
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.chat_voice import asks_for_voice,voice_request,request_for_contact,settings
from app.chat import ChatService
from app.chat_requests import ConversationRequests
from app.chat_assets import ChatAssets
from app.gallery_groups import GalleryGroups
from app.jobs import StudioJobs
from app.model_tasks import ModelTasks
from app.privacy import get_vault
from app.privacy.crypto import MAGIC,open_envelope
from app.privacy.service import PrivacyService
from app.privacy.vault import viewer
from app.voice_output import publish_voice
from test_privacy import credentials

ROOT=Path(__file__).resolve().parents[1]
VOICE={'type':'voice','text':'Guten Morgen.','instruct':'Warm und ruhig sprechen.','language':'German'}
CONTACT={'id':'preset-Ryan','name':'Testsprecher','mode':'preset','speaker':'Ryan'}

def wav():
    buffer=io.BytesIO()
    with wave.open(buffer,'wb') as audio:
        audio.setparams((1,2,24000,0,'NONE','not compressed'));audio.writeframes(b'\0\0'*2400)
    return buffer.getvalue()

def finish(jobs):
    deadline=time.monotonic()+5
    while time.monotonic()<deadline:
        if jobs.thread:jobs.thread.join(.05)
        if not jobs.snapshot()['active']:return
    raise AssertionError('Voice jobs did not finish')

class VoiceNotes(unittest.TestCase):
    def test_completed_spoken_words_enter_followup_context_and_roleplay_memory(self):
        from app.chat_voice import dialogue_content
        from test_roleplay import module
        message={'role':'assistant','content':'Gern.','status':'complete','requests':[
            dict(VOICE,status='complete'),dict(VOICE,status='failed',text='FAILED_NOTE_NOT_SPOKEN')]}
        content=dialogue_content(message)
        self.assertIn('Guten Morgen.',content);self.assertNotIn('Gern.',content);self.assertNotIn('FAILED_NOTE_NOT_SPOKEN',content)
        chunks=list(module.memory_chunks([message],0))
        self.assertIn('Guten Morgen.',chunks[0][0])

    def test_thirty_second_wav_boundary_is_enforced_without_cutting(self):
        def audio(seconds):
            buffer=io.BytesIO()
            with wave.open(buffer,'wb') as stream:
                stream.setparams((1,2,1000,0,'NONE','not compressed'));stream.writeframes(b'\0\0'*round(1000*seconds))
            return buffer.getvalue()
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);owner=ChatAssets.owner('chat:'+'a'*32,'b'*32)
            with self.assertRaisesRegex(ValueError,'30 Sekunden'):
                publish_voice(audio(30.001),{},root/'outputs/TTS',owner=owner,root=root)
            self.assertFalse((root/'outputs/TTS').exists())
            path=publish_voice(audio(30),{},root/'outputs/TTS',owner=owner,root=root)
            with wave.open(str(path),'rb') as stream:self.assertEqual(stream.getnframes()/stream.getframerate(),30)
        for text in ['x'*281,' '.join(['a']*46),'語'*101]:
            with self.assertRaises(ValueError):voice_request(json.dumps({'requests':[dict(VOICE,text=text)]}))

    @patch('app.chat_voice.contact',return_value=CONTACT)
    def test_real_qualified_tts_adapter_can_be_enabled(self,_):
        models=SimpleNamespace(spec=lambda role,identity:{'adapter':'app.models.adapters:qwen_tts'},engine=lambda *args:SimpleNamespace(installed=lambda:True))
        result=settings({'voice_enabled':True,'voice_contact':'preset-Ryan'},{'speech':'tts'},models)
        self.assertTrue(result['voice_enabled'])

    def test_explicit_intent_gate(self):
        for text in ['Schick mir eine Sprachnachricht.','Sende ein Sprachmemo, bitte.','Lies mir diesen Satz vor.','Send a voice note, whisper it.',"Send a voice note, but don't speak too loudly.",'Please read this out loud.']:
            self.assertTrue(asks_for_voice(text),text)
        for text in ['Hallo.','Ich habe eine Sprachnachricht erhalten.','Was ist eine Sprachnachricht?','How do I create a voice note?','Keine Sprachnachricht, bitte.','Do not send a voice note.','Lies das bitte nicht vor.']:
            self.assertFalse(asks_for_voice(text),text)

    def test_planner_respects_user_delivery_and_never_chooses_speaker(self):
        tasks=ModelTasks(None);calls=[]
        tasks.text=lambda *args,**kwargs:(calls.append((args,kwargs)) or json.dumps({'requests':[VOICE]}))
        self.assertEqual(tasks.plan_voice('helper','Schick mir eine Sprachnachricht, flüsternd.','Guten Morgen.',None),[VOICE])
        prompt=calls[0][0][1][0]['content']
        self.assertIn('follow it exactly',prompt);self.assertIn('Otherwise choose',prompt)
        self.assertIn('Never select a speaker',prompt);self.assertIn('flüsternd',calls[0][0][1][1]['content'])
        self.assertEqual(tasks.plan_voice('helper','Hallo.','Guten Morgen.',None),[])
        self.assertEqual(len(calls),1)
        for request in [dict(VOICE,type='shell'),dict(VOICE,text='x'*1201),dict(VOICE,path='secret'),dict(VOICE,language='Klingon')]:
            with self.assertRaises(ValueError):voice_request(json.dumps({'requests':[request]}))

    def fixture(self,root):
        jobs=StudioJobs(root/'job.json');engine=SimpleNamespace(installed=lambda:True,unload=lambda:None)
        models=SimpleNamespace(snapshot=lambda:{'defaults':{'orchestration':'helper','text_to_image':'image','speech':'tts'}},
            spec=lambda role,identity:{'id':identity,'adapter':'qwen_tts' if role=='speech' else 'llama_cpp'},engine=lambda *args:engine)
        chat=ChatService(jobs,lambda:None,root,engine);requests=ConversationRequests(chat,models,lambda engine:None);chat.requests=requests
        return chat,requests,models

    @patch('app.chat_voice.contact',return_value=CONTACT)
    def test_per_chat_voice_settings_and_queue_independent_of_images(self,_):
        with tempfile.TemporaryDirectory() as temp:
            chat,requests,models=self.fixture(Path(temp));identity=chat.current;other=chat.new()['current']
            config={'enabled':False,'instruct_model':'helper','image_model':'image','voice_enabled':True,'voice_contact':'preset-Ryan','voice_model':'tts'}
            requests.configure(identity,config);self.assertFalse(requests.profile(chat.conversations[other])['voice_enabled'])
            self.assertEqual(chat.store.load()[identity]['requests_profile']['voice_contact'],'preset-Ryan')
            calls=[];requests.tasks=SimpleNamespace(plan_image=lambda *args:self.fail('Images disabled'),plan_voice=lambda *args:[VOICE],
                voice=lambda model,contact,request,job,token,**kw:(calls.append((model,contact,request)) or {'url':'/voice.wav','speaker':'Testsprecher'}))
            answer={'role':'assistant','content':'Guten Morgen.'};chat.conversations[identity]['messages'].append(answer)
            gate=threading.Event();chat.jobs.start('test','busy',0,lambda job:gate.wait(2),lambda:None)
            requests.after_reply(identity,'Schick mir eine Sprachnachricht.',answer,SimpleNamespace(check=lambda:None))
            queued=chat.jobs.snapshot()['queue'];self.assertEqual(len(queued),1);self.assertEqual(queued[0]['kind'],'audio')
            requests.configure(identity,{**config,'voice_contact':'another-speaker'})
            gate.set();finish(chat.jobs)
            self.assertEqual(calls[0][1],'preset-Ryan');self.assertEqual(answer['requests'][0]['status'],'complete')
            temporary=chat.new(True)['current']
            requests.configure(temporary,config)
            self.assertTrue(requests.profile(chat.conversations[temporary])['voice_enabled'])
            self.assertNotIn(temporary,chat.store.load())

    @patch('app.chat_voice.contact',return_value=CONTACT)
    def test_chat_reply_knows_it_can_send_voice_and_delete_cancels_queued_voice(self,_):
        with tempfile.TemporaryDirectory() as temp:
            chat,requests,_models=self.fixture(Path(temp));identity=chat.current;histories=[]
            chat.engine.generate=lambda history,limit,temperature,job,update:(histories.append(history),update('Gern.',{'status':'complete'}))
            requests.configure(identity,{'enabled':False,'instruct_model':'helper','image_model':'image','voice_enabled':True,'voice_contact':'preset-Ryan','voice_model':'tts'})
            requests.tasks=SimpleNamespace(plan_voice=lambda *args:[])
            chat.send('Schick mir eine Sprachnachricht.',identity);finish(chat.jobs)
            self.assertIn('CAN send local voice notes',histories[0][0]['content'])
            snapshot=chat.snapshot(identity)['messages'][-1];self.assertTrue(snapshot['voice_only']);self.assertIn('keine Sprachnachricht vorbereitet',snapshot['request_error'])
            requests.tasks=SimpleNamespace(voice=lambda *args,**kwargs:self.fail('Deleted voice must not run'))
            gate=threading.Event();chat.jobs.start('test','busy',0,lambda job:gate.wait(2),lambda:None)
            requests.enqueue(identity,chat.conversations[identity]['messages'][-1],requests.profile(chat.conversations[identity]),VOICE)
            chat.delete(identity);self.assertEqual(chat.jobs.snapshot()['queue'],[]);gate.set();finish(chat.jobs)

    @patch('app.chat_voice.contact')
    def test_clone_reuses_reference_without_claiming_delivery_support(self,contact):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);profile='a'*32;reference=root/'inference/TTS/voices'/(profile+'.wav');reference.parent.mkdir(parents=True);reference.write_bytes(wav())
            contact.return_value={'id':profile,'name':'Clone fixture','profile':profile,'mode':'clone','config':{'transcript':'Fixture reference'}}
            request=request_for_contact(profile,VOICE,root)
            self.assertFalse(request['instruct_applied']);self.assertEqual(request['reference'],str(reference.resolve()))
            contact.return_value['profile']='../other'
            with self.assertRaises(ValueError):request_for_contact(profile,VOICE,root)

    def test_protected_wav_is_sealed_before_first_write_and_chat_export_is_sealed(self):
        for prefix in ['chat','roleplay']:
            with self.subTest(prefix=prefix),tempfile.TemporaryDirectory() as temp:
                root=Path(temp);scope=prefix+':'+'a'*32;token='b'*32;owner=ChatAssets.owner(scope,token);vault=get_vault(root)
                key,config,_=credentials(scope);vault.create(scope,config)
                original_write=Path.write_bytes;writes=[]
                def write(path,data):
                    if path.suffix=='.part':writes.append(data);self.assertTrue(data.startswith(MAGIC))
                    return original_write(path,data)
                with patch.object(Path,'write_bytes',write):
                    path=publish_voice(wav(),{'text':'VOICE_FIXTURE_SECRET'},root/'outputs/TTS',owner=owner,root=root)
                self.assertEqual(len(writes),2);self.assertEqual(open_envelope(path.read_bytes(),scope,key),wav())
                self.assertNotIn(b'VOICE_FIXTURE_SECRET',path.with_suffix('.meta').read_bytes())
                with patch('app.paths.OUTPUTS',root/'outputs'):
                    group=GalleryGroups(root/'data/opengym.sqlite3').assign_voice(scope,'Secret title','TTS/'+path.name)
                self.assertTrue(group)
                export=root/('outputs/Qwen' if prefix=='chat' else 'outputs/plugins/roleplay');export.mkdir(parents=True)
                tasks=ModelTasks(SimpleNamespace(root=root,outputs=export,id=prefix,models=SimpleNamespace(engine=lambda *args:SimpleNamespace(installed=lambda:True,supports_private_voice=True,generate=lambda request,job:{'path':str(path),'clips':[{'metadata':{'duration':.1}}]},unload=lambda:None)),prepare=lambda engine:None))
                with patch('app.chat_voice.contact',return_value=CONTACT),patch('app.paths.OUTPUTS',root/'outputs'):
                    result=tasks.voice('tts','preset-Ryan',VOICE,SimpleNamespace(report=lambda *a,**k:None,check=lambda:None,publish=lambda *a:None),token,(scope,'Fixture'))
                self.assertIn('?private='+scope,result['url']);self.assertTrue((export/(token+'.wav')).read_bytes().startswith(MAGIC))
                self.assertTrue((export/(token+'.meta')).read_bytes().startswith(MAGIC))
                self.assertEqual(vault.scope_for(export/(token+'.wav')),scope)

    def test_public_chat_delete_removes_voice_original_copy_and_group_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);scope='chat:'+'a'*32;token='b'*32;export=root/'outputs/Qwen';export.mkdir(parents=True)
            path=publish_voice(wav(),{'text':'Fixture'},root/'outputs/TTS',owner=ChatAssets.owner(scope,token),root=root)
            foreign=publish_voice(wav(),{'text':'Other'},root/'outputs/TTS',name='unrelated',root=root)
            (export/(token+'.wav')).write_bytes(wav());(export/(token+'.meta')).write_text(json.dumps({'source':'TTS/'+path.name}))
            with patch('app.paths.OUTPUTS',root/'outputs'):
                groups=GalleryGroups(root/'data/opengym.sqlite3');groups.assign_voice(scope,'Fixture','TTS/'+path.name)
                ChatAssets(root,export,scope).delete({'messages':[{'requests':[{'id':token,'type':'voice','asset':'TTS/'+path.name}]}]})
            self.assertFalse(path.exists());self.assertFalse(path.with_suffix('.meta').exists());self.assertFalse((export/(token+'.wav')).exists());self.assertTrue(foreign.exists());self.assertEqual(groups.snapshot(),[])

    def test_existing_voice_migrates_with_pin_and_deletes_without_decrypting(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);vault=get_vault(root);jobs=StudioJobs(root/'job.json');chat=ChatService(jobs,lambda:None,root,SimpleNamespace(installed=lambda:True),privacy=vault)
            identity=chat.current;scope='chat:'+identity;token='b'*32
            original=publish_voice(wav(),{'text':'VOICE_FIXTURE_SECRET'},root/'outputs/TTS',owner=ChatAssets.owner(scope,token),root=root)
            copy=chat.directory/(token+'.wav');copy.write_bytes(wav());copy.with_suffix('.meta').write_text(json.dumps({'source':'TTS/'+original.name}))
            chat.conversations[identity]['messages']=[{'role':'assistant','content':'Fixture','requests':[{'id':token,'type':'voice','asset':'TTS/'+original.name}]}];chat._save(identity)
            privacy=PrivacyService(SimpleNamespace(chat=chat,jobs=jobs),vault);key,config,encoded=credentials(scope);session=viewer.set('voice-fixture')
            try:
                with patch('app.paths.OUTPUTS',root/'outputs'):
                    groups=GalleryGroups(root/'data/opengym.sqlite3');groups.assign_voice(scope,'Fixture','TTS/'+original.name)
                    privacy.protect(scope,config,encoded,{'name':'Fixture lock'})
                    for path in [original,original.with_suffix('.meta'),copy,copy.with_suffix('.meta')]:self.assertTrue(path.read_bytes().startswith(MAGIC))
                    privacy.lock(scope);privacy.delete(scope)
                self.assertFalse(original.exists());self.assertFalse(copy.exists());self.assertEqual(groups.snapshot(),[])
            finally:viewer.reset(session)

    @patch('app.chat_voice.contact',return_value=CONTACT)
    def test_roleplay_voice_runs_with_images_disabled(self,_):
        from test_roleplay import Roleplays
        fixture=Roleplays()
        with tempfile.TemporaryDirectory() as temp:
            service=fixture.setup_service(Path(temp));identity=fixture.identity;calls=[]
            service.update({'id':identity,'scenario':'Ein neutraler Testraum.','images':False,'voice_enabled':True,'voice_contact':'preset-Ryan','voice_model':'tts'})
            fixture.tasks.plan_voice=lambda *args:[VOICE]
            fixture.tasks.voice=lambda model,contact,request,job,token,**kw:(calls.append(contact) or {'url':'/test.wav'})
            service.send({'id':identity,'message':'Schick mir eine Sprachnachricht.'});fixture.finish_jobs()
            self.assertEqual(calls,['preset-Ryan']);self.assertEqual(service.chats[identity]['messages'][-1]['requests'][0]['status'],'complete')
            self.assertTrue(service.chats[identity]['messages'][-1]['voice_only'])
            self.assertIn('CAN send voice notes',fixture.engine.histories[0][0]['content'])

if __name__=='__main__':unittest.main()
