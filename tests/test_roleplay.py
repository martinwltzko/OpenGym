import importlib.util
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch

from app.jobs import StudioJobs
from app.model_tasks import image_request, asks_for_image, ModelTasks

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('test_roleplay_backend',ROOT/'plugins/src/roleplay/backend.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class Engine:
    model_name='Test story'
    def __init__(self):self.histories=[]
    def installed(self):return True
    def unload(self):pass
    def generate(self,history,max_tokens,temperature,job,update):
        self.histories.append(history)
        update('Mira gibt dir einen roten Schlüssel.',{'status':'complete'})


class Tasks:
    def __init__(self):self.calls=[];self.fail_at=None;self.image_calls=[]
    def text(self,model,prompt,job,*args,**kwargs):
        self.calls.append((model,prompt));job.check()
        if len(self.calls)==self.fail_at:raise RuntimeError('Test failure')
        return 'Mira besitzt einen roten Schlüssel. Das Tor bleibt verschlossen.'
    def release(self,model):pass
    def group_images(self,*args):pass
    def plan_image(self,model,user,reply,job,**kwargs):return [{'type':'image','prompt':'A small red key in a library'}]
    def image(self,model,prompt,job,token,**kwargs):
        self.image_calls.append((model,prompt));return {'url':'/api/media/plugins/roleplay/'+token+'.png','prompt':prompt}


class Roleplays(unittest.TestCase):
    def setup_service(self,root):
        data=root/'data';data.mkdir();outputs=root/'outputs';outputs.mkdir()
        self.engine=Engine();self.tasks=Tasks();self.jobs=StudioJobs(root/'job.json')
        models=SimpleNamespace(snapshot=lambda:{'defaults':{'chat':'story','orchestration':'helper','text_to_image':'picture'},
            'providers':[]},engine=lambda role,identity:self.engine,spec=lambda role,identity:{'id':identity})
        self.context=SimpleNamespace(root=root,data=data,outputs=outputs,models=models,jobs=self.jobs,tasks=self.tasks,
            prepare=lambda engine:None,enabled=lambda:True)
        self.service=module.Roleplay(self.context,start=False)
        self.identity=self.service.new({'title':'Die Bibliothek','scenario':'Mira bewacht eine Bibliothek.','images':False,
            'characters':[{'id':'b'*32,'name':'Mira','description':'Eine Bibliothekarin mit roten Haaren und grüner Jacke.'}]})['id']
        return self.service

    def finish_jobs(self):
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            thread=self.jobs.thread
            if thread:thread.join(.1)
            if not self.jobs.snapshot()['active']:return
        self.fail('Queued jobs did not finish')

    def test_existing_roleplays_without_cast_keep_editable_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            service=self.setup_service(Path(directory))
            identity=service.new({'title':'Legacy','scenario':'A quiet library.'})['id']
            service.update({'id':identity,'scenario':'A quiet library.','characters':[],'max_tokens':1024})
            self.assertEqual(service.get(identity)['profile']['max_tokens'],1024)
            draft=service.new({'setup_complete':False,'characters':[]})['id']
            with self.assertRaises(ValueError):
                service.update({'id':draft,'scenario':'A new scene.','setup_complete':True,'characters':[]})

    def test_memory_save_retries_a_transient_windows_file_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            service=self.setup_service(Path(directory));replace=Path.replace;attempts=[]
            def transient(source,target):
                attempts.append(source)
                if len(attempts)==1:raise PermissionError('Synthetic transient lock')
                return replace(source,target)
            with patch.object(Path,'replace',new=transient):service.save(self.identity)
            self.assertEqual(len(attempts),2)
            self.assertTrue(service.path(self.identity).is_file())

    def test_json_created_at_start_and_memory_reused_after_close(self):
        with tempfile.TemporaryDirectory() as directory:
            service=self.setup_service(Path(directory));identity=self.identity
            self.assertTrue(service.path(identity).is_file())
            service.call('open',{'id':identity,'client':'phone-123456'})
            service.send({'id':identity,'message':'Ich brauche den Schlüssel.'});self.finish_jobs()
            self.assertEqual(self.tasks.calls,[])
            service.close({'id':identity,'client':'phone-123456'});self.finish_jobs()
            memory=json.loads(service.path(identity).read_text(encoding='utf-8'))
            self.assertEqual(memory['through'],2)
            self.assertEqual(memory['compaction']['state'],'complete')
            self.assertIn('roten Schlüssel',memory['summary'])
            service.call('open',{'id':identity,'client':'desktop-1234'})
            service.send({'id':identity,'message':'Welche Farbe hat er?'});self.finish_jobs()
            history=self.engine.histories[-1]
            self.assertIn('roten Schlüssel',history[0]['content'])
            self.assertEqual(len(history),2)  # compressed context + new message, no duplicated old transcript
            self.assertEqual(len(service.store.load()[identity]['messages']),4)
            self.assertEqual(self.tasks.calls[0][0],'helper')

    def test_last_device_closes_and_duplicate_close_cannot_enqueue_twice(self):
        with tempfile.TemporaryDirectory() as directory:
            service=self.setup_service(Path(directory));identity=self.identity
            for client in ['phone-123456','desktop-1234']:service.call('open',{'id':identity,'client':client})
            service.send({'id':identity,'message':'Hallo Mira.'});self.finish_jobs()
            service.close({'id':identity,'client':'phone-123456'})
            self.assertEqual(self.tasks.calls,[])
            gate=threading.Event()
            self.jobs.start('other','busy',0,lambda job:gate.wait(2),lambda:None)
            service.close({'id':identity,'client':'desktop-1234'})
            service.close({'id':identity,'client':'desktop-1234'})
            self.assertEqual(len(self.jobs.snapshot()['queue']),1)
            gate.set();self.finish_jobs()
            self.assertEqual(len(self.tasks.calls),1)

    def test_reopen_defers_queued_compaction_and_cancel_keeps_old_memory(self):
        with tempfile.TemporaryDirectory() as directory:
            service=self.setup_service(Path(directory));identity=self.identity
            service.send({'id':identity,'message':'Hallo.'});self.finish_jobs()
            gate=threading.Event()
            self.jobs.start('other','busy',0,lambda job:gate.wait(2),lambda:None)
            service.close({'id':identity,'client':'phone-123456'})
            service.call('open',{'id':identity,'client':'desktop-1234'})
            gate.set();self.finish_jobs()
            self.assertEqual(self.tasks.calls,[])
            self.assertEqual(service.memories[identity]['through'],0)
            gate.clear();self.jobs.start('other','busy',0,lambda job:gate.wait(2),lambda:None)
            service.close({'id':identity,'client':'desktop-1234'})
            queued=service.memories[identity]['compaction']['job_id']
            self.jobs.cancel(queued)
            self.assertEqual(service.memories[identity]['compaction']['state'],'cancelled')
            self.assertEqual(service.memories[identity]['through'],0)
            gate.set();self.finish_jobs()

    def test_failed_partial_compaction_does_not_advance_past_lost_text(self):
        with tempfile.TemporaryDirectory() as directory:
            service=self.setup_service(Path(directory));identity=self.identity
            chat=service.chats[identity]
            chat['messages']=[{'role':'user','status':'complete','content':'abc '*900+'KEEP_THE_END'}]
            service.save(identity);self.tasks.fail_at=2
            service.close({'id':identity,'client':'phone-123456'});self.finish_jobs()
            self.assertEqual(service.memories[identity]['through'],0)
            self.assertEqual(service.memories[identity]['summary'],'')
            self.tasks.fail_at=None
            service.close({'id':identity,'client':'phone-123456'});self.finish_jobs()
            self.assertEqual(service.memories[identity]['through'],1)
            self.assertTrue(any('KEEP_THE_END' in prompt[-1]['content'] for _,prompt in self.tasks.calls))

    def test_images_are_attached_and_settings_do_not_change_global_models(self):
        with tempfile.TemporaryDirectory() as directory:
            service=self.setup_service(Path(directory));identity=self.identity
            profile=dict(service.chats[identity]['profile'],id=identity,title='Mira',images=True,instruct_model='instruct',image_model='image-custom')
            service.update(profile)
            service.send({'id':identity,'message':'Zeig mir ein Bild des Schlüssels.'});self.finish_jobs()
            request=service.chats[identity]['messages'][-1]['requests'][0]
            self.assertEqual(request['status'],'complete')
            self.assertTrue(request['url'].startswith('/api/media/plugins/roleplay/'))
            self.assertEqual(self.tasks.image_calls[0][0],'image-custom')
            self.assertEqual(service.context.models.snapshot()['defaults']['chat'],'story')
            restored=module.Roleplay(self.context,start=False)
            self.assertEqual(restored.chats[identity]['messages'][-1]['requests'][0]['url'],request['url'])
            with self.assertRaises(ValueError):restored.download('../outside')

    def test_recovery_keeps_json_and_transcript_and_expires_abandoned_clients(self):
        with tempfile.TemporaryDirectory() as directory:
            service=self.setup_service(Path(directory));identity=self.identity
            service.send({'id':identity,'message':'Hallo.'});self.finish_jobs()
            service.call('open',{'id':identity,'client':'phone-123456'})
            service.leases[identity]['phone-123456']=time.time()-90
            self.assertFalse(service.opened(identity))
            restored=module.Roleplay(self.context,start=False)
            self.assertEqual(restored.memories[identity]['compaction']['state'],'pending')
            restored.queue_memory(identity);self.finish_jobs()
            self.assertEqual(restored.memories[identity]['through'],2)

    def test_preview_has_public_url_and_quality_is_per_conversation(self):
        with tempfile.TemporaryDirectory() as directory:
            service=self.setup_service(Path(directory));identity=self.identity
            self.jobs.state.update(active=True,preview={'revision':'job:3','step':3,'total':20,'image_path':'C:/private/preview.png'})
            state=service.state({'id':identity})
            self.assertEqual(state['job']['preview']['url'],'/api/preview?v=job:3')
            self.assertNotIn('image_path',state['job']['preview'])
            self.assertEqual(state['chat']['profile']['image_quality'],'standard')
            with self.assertRaises(ValueError):service.profile(dict(state['chat']['profile'],image_quality='unbounded'))

    def test_delete_cancels_queued_memory_removes_json_and_syncs_other_devices(self):
        with tempfile.TemporaryDirectory() as directory:
            service=self.setup_service(Path(directory));identity=self.identity
            service.send({'id':identity,'message':'Hallo.'});self.finish_jobs()
            gate=threading.Event();self.jobs.start('other','busy',0,lambda job:gate.wait(2),lambda:None)
            try:
                service.close({'id':identity,'client':'phone-123456'})
                self.assertEqual(len(self.jobs.snapshot()['queue']),1)
                self.assertTrue(service.call('delete',{'id':identity})['deleted'])
                self.assertFalse(service.path(identity).exists());self.assertNotIn(identity,service.store.load())
                self.assertEqual(self.jobs.snapshot()['queue'],[]);self.assertFalse(self.jobs.cancelled.is_set())
                state=service.state({'id':identity,'client':'desktop-1234'})
                self.assertTrue(state['missing']);self.assertIsNone(state['chat'])
                self.assertTrue(service.close({'id':identity,'client':'phone-123456'})['closed'])
            finally:gate.set();self.finish_jobs()

    def test_setup_draft_requires_initial_scene_before_chat(self):
        with tempfile.TemporaryDirectory() as directory:
            service=self.setup_service(Path(directory))
            profile=dict(service.chats[self.identity]['profile'],scenario='',setup_complete=False)
            identity=service.new(profile)['id']
            with self.assertRaisesRegex(ValueError,'Setup'):service.send({'id':identity,'message':'Hallo'})
            self.assertFalse(service.state({'id':identity})['chat']['profile']['setup_complete'])
            service.update(dict(profile,id=identity,scenario='Mira öffnet das Tor.',setup_complete=True))
            service.send({'id':identity,'message':'Hallo Mira.'});self.finish_jobs()
            self.assertIn('roten Haaren',self.engine.histories[-1][0]['content'])

    def test_reference_is_persisted_and_client_cannot_replace_its_owned_file(self):
        with tempfile.TemporaryDirectory() as directory:
            service=self.setup_service(Path(directory));identity=self.identity
            service.reference({'id':identity,'character':'b'*32});self.finish_jobs()
            chat=service.chats[identity];reference=chat['profile']['characters'][0]['reference']
            self.assertEqual(reference['status'],'complete');self.assertEqual(len(chat['setup_assets']),1)
            modified=dict(chat['profile'],id=identity)
            modified['characters']=[dict(modified['characters'][0],reference={'id':'c'*32,'asset':'MOSS/other-chat.png'})]
            service.update(modified)
            self.assertEqual(chat['profile']['characters'][0]['reference']['id'],reference['id'])
            restored=module.Roleplay(self.context,start=False)
            self.assertEqual(restored.chats[identity]['profile']['characters'][0]['reference']['url'],reference['url'])

    def test_completed_character_reference_routes_scene_through_composition(self):
        with tempfile.TemporaryDirectory() as directory:
            service=self.setup_service(Path(directory));identity=self.identity
            service.reference({'id':identity,'character':'b'*32});self.finish_jobs()
            profile=dict(service.chats[identity]['profile'],id=identity,images=True)
            service.update(profile)
            self.tasks.plan_image=lambda *args,**kwargs:[{'type':'image','prompt':'Mira at the library gate','characters':['b'*32]}]
            self.tasks.scene=Mock(return_value={'url':'/synthetic-final.png','asset':'Qwen-Image/final.png'})
            service.send({'id':identity,'message':'Zeig mir ein Bild von Mira.'});self.finish_jobs()
            self.tasks.scene.assert_called_once()
            self.assertEqual(self.tasks.scene.call_args.args[3][0]['reference']['status'],'complete')
            self.assertEqual(service.chats[identity]['messages'][-1]['requests'][0]['url'],'/synthetic-final.png')

    def test_deleting_roleplay_removes_reference_export_and_cancels_queued_reference(self):
        with tempfile.TemporaryDirectory() as directory:
            service=self.setup_service(Path(directory));identity=self.identity
            service.reference({'id':identity,'character':'b'*32});self.finish_jobs()
            reference=service.chats[identity]['setup_assets'][0]
            export=self.context.outputs/(reference['id']+'.png');export.write_bytes(b'synthetic portrait')
            export.with_suffix('.meta').write_text('{}')
            gate=threading.Event();self.jobs.start('other','unrelated',0,lambda job:gate.wait(2),lambda:None)
            try:
                service.reference({'id':identity,'character':'b'*32})
                service.delete({'id':identity})
                self.assertFalse(export.exists());self.assertFalse(export.with_suffix('.meta').exists())
                self.assertEqual(self.jobs.snapshot()['queue'],[]);self.assertFalse(self.jobs.cancelled.is_set())
            finally:gate.set();self.finish_jobs()


class RequestTools(unittest.TestCase):
    def test_chat_images_default_to_full_resolution_and_50_steps(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=root/'outputs/MOSS/test.png';source.parent.mkdir(parents=True)
            source.write_bytes(b'png');export=root/'outputs/plugins/test';export.mkdir(parents=True)
            requests=[];released=[]
            engine=SimpleNamespace(installed=lambda:True,validate=lambda config:requests.append(config),
                generate=lambda *args,**kwargs:([str(source)],None,'Done'),unload=lambda:released.append(True))
            context=SimpleNamespace(root=root,outputs=export,id='test',models=SimpleNamespace(engine=lambda *args:engine),prepare=lambda engine:None)
            job=SimpleNamespace(check=lambda:None,report=lambda *a,**k:None,preview=lambda *a:None,publish=lambda *a:None)
            tasks=ModelTasks(context);result=tasks.image('picture','A red key',job,'a'*32)
            self.assertEqual((requests[0]['width'],requests[0]['height'],requests[0]['steps']),(1024,1024,50))
            self.assertEqual(result['asset'],'MOSS/test.png')
            self.assertTrue((export/('a'*32+'.png')).is_file())
            self.assertEqual(released,[True])
            tasks.image('picture','A red key',job,'b'*32,quality='draft')
            self.assertEqual((requests[1]['width'],requests[1]['steps']),(512,20))

    def test_unsolicited_or_incidental_images_cannot_start_jobs(self):
        for text in ['Hallo Mira, ich öffne die Tür.','Ich habe ein Bild gefunden.','Kannst du Bilder erzeugen?',
                     'Erstelle kein Bild.','Please create no images.','Can you create images?',
                     'Bitte analysiere das Bild.','Zeig mir den Bildschirm.','Do not generate an image.']:
            self.assertFalse(asks_for_image(text),text)
        for text in ['Erstelle ein Bild des roten Schlüssels.','Zeig mir eine Illustration des Kompasses.',
                     'Please draw a garden.','Ein Foto bitte.','Erzeuge ein Bild von Mira.',
                     'Ich möchte ein Bild von Mira.','Kannst du mir ein Bild von Mira erzeugen?']:
            self.assertTrue(asks_for_image(text),text)

    def test_only_one_bounded_image_request_is_permitted(self):
        self.assertEqual(image_request('{"requests":[]}'),[])
        self.assertEqual(image_request('```json\n{"requests":[{"type":"image","prompt":"A red key"}]}\n```')[0]['type'],'image')
        for bad in [
            '{"requests":[{"type":"shell","prompt":"delete files"}]}',
            '{"requests":[{"type":"image","prompt":"red key","path":"C:/outside"}]}',
            '{"requests":[],"endpoint":"https://example.com"}',
            '{"requests":[{"type":"image","prompt":"abc"},{"type":"image","prompt":"def"}]}']:
            with self.assertRaises(ValueError):image_request(bad)

    def test_small_instruct_tasks_use_resident_cpu_without_preparing_gpu(self):
        calls=[]
        engine=SimpleNamespace(installed=lambda:True,generate_background=lambda messages,limit,job,update,**kwargs:(calls.append((limit,kwargs)),update('{"requests":[]}',{'status':'complete'})))
        context=SimpleNamespace(models=SimpleNamespace(engine=lambda role,identity:engine,spec=lambda role:{'id':'helper'}),prepare=lambda engine:self.fail('Must not swap GPU models'))
        job=SimpleNamespace(check=lambda:None,report=lambda *args,**kwargs:None)
        self.assertEqual(ModelTasks(context).plan_image('helper','Hallo','Willkommen',job),[])
        self.assertEqual(calls,[])
        self.assertEqual(ModelTasks(context).plan_image('helper','Erstelle ein Bild des Schlüssels.','Hier ist er.',job),[])
        self.assertEqual(calls[0][0],384)
        self.assertEqual(calls[0][1]['response_format']['type'],'json_schema')


if __name__=='__main__':unittest.main()
