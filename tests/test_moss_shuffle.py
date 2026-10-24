"""Only temporary databases and synthetic two-pixel images; no installed models."""
import json
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from app.jobs import StudioJobs
from app.plugins import PluginManager

ROOT=Path(__file__).resolve().parents[1]


class MossShuffle(unittest.TestCase):
    def fixture(self,root):
        (root/'plugins').mkdir()
        shutil.copyfile(ROOT/'plugins/moss-shuffle.zip',root/'plugins/moss-shuffle.zip')
        settings=SimpleNamespace(preferences={},lock=threading.RLock(),_save_preferences=lambda:None)
        calls=[];test=self
        class Engine:
            hook=None
            released=0
            nested=False
            corrupt=False
            def installed(self):return True
            def unload(self):self.released+=1
            def validate(self,request):
                test.assertEqual(request['num_images'],1)
                test.assertEqual(request['offload'],'auto')
                test.assertEqual(request['width']%16,0);test.assertEqual(request['height']%16,0)
            def generate(self,request,progress,preview=None):
                if self.hook:self.hook()
                for step in range(request['steps']):progress((step+1,request['steps']),desc='Sampling')
                calls.append(dict(request));folder=root/'outputs/MOSS';folder.mkdir(parents=True,exist_ok=True)
                target=folder/f'test-{len(calls)}.png';Image.new('RGB',(2,2),'green').save(target)
                parameters=dict(request,prompt='Wrong prompt') if self.corrupt else dict(request)
                if self.nested:parameters={'schema_version':1,'parameters':parameters}
                target.with_suffix('.meta').write_text(json.dumps({'parameters':parameters}),encoding='utf-8')
                return [str(target)],str(target.with_suffix('.meta')),'Saved'
        engine=Engine()
        provider={'id':'moss-sft','label':'MOSS SFT','adapter':'app.models.adapters:moss','installed':True,'capabilities':['text_to_image']}
        models=SimpleNamespace(spec=lambda role,identity=None:dict(provider),engine=lambda role,identity=None:engine,snapshot=lambda:{'providers':[provider]})
        jobs=StudioJobs(root/'jobs.json');studio=SimpleNamespace(settings=settings,models=models,jobs=jobs,prepare_engine=lambda engine:None)
        manager=PluginManager(studio,root);manager.toggle('moss-shuffle',True)
        service=manager.active('moss-shuffle')['service']
        return service,jobs,engine,calls,studio

    def wait(self,jobs):
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            thread=jobs.thread
            if thread:thread.join(.05)
            if not jobs.snapshot()['active']:return
        self.fail('Test queue did not finish')

    def request(self,count='3'):
        return {'name':'Synthetic series','model':'moss-sft','count':count,'size':512,'steps':12,'ratio':'auto',
            'prompts':[{'prompt':'A red lighthouse','ratio':'16:9'},{'prompt':'A blue garden','ratio':'auto'}]}

    def test_random_prompts_fixed_format_priority_and_shared_parameters_group_all_results(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);service,jobs,engine,calls,_=self.fixture(root)
            selections=iter([0,1,0]);data=self.request();data['ratio']='4:3'
            def choice(values):
                self.assertIsInstance(values,list)  # Fixed entry/default ratios must never draw a random ratio.
                return values[next(selections)]
            with patch('secrets.choice',side_effect=choice):
                result=service.generate(data);data['prompts'].clear();self.wait(jobs)
            batch=service.batch(result['id']);self.assertEqual(batch['status'],'completed')
            self.assertEqual([r['prompt'] for r in calls],['A red lighthouse','A blue garden','A red lighthouse'])
            self.assertEqual([r['steps'] for r in calls],[12]*3)
            self.assertGreater(calls[0]['width']/calls[0]['height'],1.7)
            self.assertLess(calls[1]['width']/calls[1]['height'],1.4)
            self.assertEqual(len(service.groups.snapshot()),1)
            self.assertEqual(len(service.groups.snapshot()[0]['images']),3)
            self.assertEqual(len(list(service.context.outputs.glob('*.png'))),3)
            self.assertEqual(service.results({'id':result['id']})['total'],3)
            self.assertGreaterEqual(engine.released,1)

    def test_nested_worker_metadata_matches_the_persisted_draw_and_is_not_resampled_per_step(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);service,jobs,engine,calls,_=self.fixture(root);engine.nested=True
            data=self.request('2');data['ratio']='1:1'
            with patch('secrets.choice',side_effect=lambda values:values[-1]) as choice:
                result=service.generate(data);self.wait(jobs)
            self.assertEqual(choice.call_count,2)  # Two whole images, not 24 sampling steps.
            for index,request in enumerate(calls):
                item=service.image(result['id'],index)
                for metadata_path in (root/'outputs'/item['asset'],service.context.outputs/item['output']):
                    metadata=json.loads(metadata_path.with_suffix('.meta').read_text(encoding='utf-8'))
                    self.assertEqual(metadata['shuffle']['prompt'],request['prompt'])
                    self.assertEqual(metadata['shuffle']['seed'],request['seed'])
                    self.assertEqual(metadata['shuffle']['ratio'],item['ratio'])
                    self.assertEqual(metadata['parameters']['parameters']['prompt'],item['prompt'])
                    self.assertEqual(item['seed'],request['seed'])

    def test_wrong_worker_configuration_fails_without_mislabeling_or_grouping_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            service,jobs,engine,_,_=self.fixture(Path(temporary));engine.corrupt=True
            result=service.generate(self.request('1'));self.wait(jobs)
            batch=service.batch(result['id'])
            self.assertEqual(batch['status'],'failed');self.assertEqual(batch['completed'],'0')
            self.assertIn('Bildkonfiguration',batch['error'])
            self.assertFalse(service.groups.snapshot());self.assertFalse(list(service.context.outputs.glob('*.png')))

    def test_history_removal_retains_images_metadata_and_spaces_and_rejects_active_batches(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);service,jobs,_,_,_=self.fixture(root)
            result=service.generate(self.request('1'));self.wait(jobs)
            item=service.image(result['id'],0);archive=service.download(result['id'])
            groups=service.groups.snapshot()
            retained=[root/'outputs'/item['asset'],service.context.outputs/item['output']]
            retained += [path.with_suffix('.meta') for path in retained]
            original={path:path.read_bytes() for path in retained}
            self.assertEqual(service.call('forget',{'id':result['id']}),{'removed':1})
            self.assertFalse(archive.exists());self.assertEqual(service.groups.snapshot(),groups)
            self.assertEqual({path:path.read_bytes() for path in retained},original)
            self.assertEqual(service.privacy_jobs(result['id']),[])
            gate=threading.Event();jobs.start('unrelated','keep',0,lambda job:gate.wait(10),lambda:None)
            try:
                active=service.generate(self.request())
                with self.assertRaises(ValueError):service.call('forget',{'id':active['id']})
                # A finished history entry can be cleared while another series is waiting.
                with service.connect() as db:db.execute("INSERT INTO batches SELECT ?,created_at,updated_at,'failed',config,'0',NULL,NULL,'' FROM batches WHERE id=?",('f'*32,active['id']))
                self.assertEqual(service.call('forget',{'all_finished':True}),{'removed':1})
                self.assertEqual(service.history({})['items'][0]['id'],active['id'])
                service.call('cancel',{'id':active['id']})
                self.assertEqual(service.call('forget',{'id':active['id']}),{'removed':1})
                self.assertEqual(service.history({})['items'],[])
            finally:gate.set();self.wait(jobs)

    def test_forgotten_series_still_allows_folder_pin_to_cover_plugin_copies(self):
        from app.privacy.service import PrivacyService
        from app.privacy.vault import viewer
        from app.privacy.crypto import MAGIC
        from test_privacy import credentials
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            with patch('app.paths.OUTPUTS',root/'outputs'):
                service,jobs,_,_,studio=self.fixture(root)
                studio.plugins=SimpleNamespace(loaded={'moss-shuffle':{'service':service}})
                result=service.generate(self.request('1'));self.wait(jobs)
                batch=service.batch(result['id']);item=service.image(result['id'],0)
                service.call('forget',{'id':result['id']})
                scope='space:'+batch['group_id'];_,config,key=credentials(scope)
                session=viewer.set('synthetic-forgotten-series')
                try:
                    PrivacyService(studio,service.vault).protect(scope,config,key,{'name':'Synthetic protected folder'})
                    self.assertTrue((service.context.outputs/item['output']).read_bytes().startswith(MAGIC))
                    self.assertTrue((root/'outputs'/item['asset']).read_bytes().startswith(MAGIC))
                finally:viewer.reset(session)

    def test_csv_import_encodings_delimiters_and_multiline_prompts_are_editable_entries_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            service,jobs,_,calls,_=self.fixture(Path(temporary))
            cases=[
                ('\ufeffprompt,ratio\n"A garden, with roses",16:9\n"A\nsecond line",\n','utf-8',
                 [{'prompt':'A garden, with roses','ratio':'16:9'},{'prompt':'A\nsecond line','ratio':'auto'}]),
                ('Beschreibung;Format\nEin grüner Wald;3:2\nEin See;Automatisch\n','utf-16',
                 [{'prompt':'Ein grüner Wald','ratio':'3:2'},{'prompt':'Ein See','ratio':'auto'}]),
                ('Ein schöner Garten\t9:16\nEin Berg\t\n','cp1252',
                 [{'prompt':'Ein schöner Garten','ratio':'9:16'},{'prompt':'Ein Berg','ratio':'auto'}]),
                ('prompt\nA mountain\nA lake\n','utf-8',
                 [{'prompt':'A mountain','ratio':'auto'},{'prompt':'A lake','ratio':'auto'}])]
            for text,encoding,expected in cases:
                with self.subTest(encoding=encoding,text=text):
                    self.assertEqual(service.upload('prompts.csv',text.encode(encoding)),{'prompts':expected})
            self.assertEqual(calls,[]);self.assertFalse(jobs.snapshot()['active'])
            self.assertEqual(service.history({})['items'],[])

    def test_csv_errors_reject_the_entire_import(self):
        with tempfile.TemporaryDirectory() as temporary:
            service,_,_,_,_=self.fixture(Path(temporary))
            for text in ('','prompt,ratio\n','prompt,ratio\nValid,1:1\nInvalid,25:1\n',
                         'prompt\nAn unquoted, comma\n','prompt,ratio\nA,b,c\n',
                         'prompt\n'+('x'*4001),'prompt\n'+'A scene\n'*1001):
                with self.subTest(text=text[:80]),self.assertRaises(ValueError):service.upload('prompts.csv',text.encode())
            with self.assertRaises(ValueError):service.upload('not-a-csv.txt',b'A scene')
            self.assertEqual(service.history({})['items'],[])

    def test_auto_format_is_drawn_for_each_image_and_results_are_paged(self):
        with tempfile.TemporaryDirectory() as temporary:
            service,jobs,_,calls,_=self.fixture(Path(temporary))
            data=self.request('26');data['prompts']=[{'prompt':'A synthetic scene','ratio':'auto'}]
            ratios=iter(['9:16','1:1']*13)
            def choice(values):return values[0] if isinstance(values,list) else next(ratios)
            with patch('secrets.choice',side_effect=choice):service.generate(data);self.wait(jobs)
            identity=service.history({})['items'][0]['id']
            self.assertLess(calls[0]['width'],calls[0]['height']);self.assertEqual(calls[1]['width'],calls[1]['height'])
            first=service.results({'id':identity});second=service.results({'id':identity,'page':2})
            self.assertEqual(len(first['items']),24);self.assertEqual(len(second['items']),2)
            self.assertEqual(first['items'][0]['index'],'25')

    def test_very_large_count_uses_one_queue_slot_and_zero_preallocated_images(self):
        with tempfile.TemporaryDirectory() as temporary:
            service,jobs,_,calls,_=self.fixture(Path(temporary));gate=threading.Event()
            jobs.start('unrelated','keep',0,lambda job:gate.wait(10),lambda:None)
            try:
                result=service.generate(self.request('1000000000000'))
                self.assertEqual(len(jobs.waiting),1);self.assertEqual(jobs.snapshot()['queue'][0]['items'],[])
                with service.connect() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM images').fetchone()[0],0)
                self.assertEqual(service.history({})['items'][0]['count'],'1000000000000')
                service.call('cancel',{'id':result['id']})
                self.assertFalse(jobs.cancelled.is_set());self.assertEqual(len(jobs.waiting),0)
            finally:gate.set();self.wait(jobs)
            self.assertEqual(calls,[])

    def test_cancellation_and_restart_resume_without_regenerating_completed_images(self):
        with tempfile.TemporaryDirectory() as temporary:
            service,jobs,engine,calls,_=self.fixture(Path(temporary));gate=threading.Event();second=threading.Event()
            def hook():
                if len(calls)==1:second.set();gate.wait(10)
            engine.hook=hook
            result=service.generate(self.request())
            try:
                self.assertTrue(second.wait(10));service.call('cancel',{'id':result['id']})
            finally:gate.set();self.wait(jobs)
            self.assertEqual(service.batch(result['id'])['completed'],'1')
            engine.hook=None
            reopened=type(service)(service.context);reopened.call('resume',{'id':result['id']});self.wait(jobs)
            self.assertEqual(len(calls),3);self.assertEqual(reopened.batch(result['id'])['status'],'completed')
            self.assertEqual(reopened.results({'id':result['id']})['total'],3)
            self.assertEqual(len(reopened.groups.snapshot()),1)

    def test_folder_pin_covers_exports_and_hides_history(self):
        from app.privacy.service import PrivacyService
        from app.privacy.vault import viewer,Locked
        from app.privacy.crypto import MAGIC
        from test_privacy import credentials
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            with patch('app.paths.OUTPUTS',root/'outputs'):
                service,jobs,_,_,studio=self.fixture(root)
                studio.plugins=SimpleNamespace(loaded={'moss-shuffle':{'service':service}})
                result=service.generate(self.request('1'));self.wait(jobs)
                batch=service.batch(result['id']);scope='space:'+batch['group_id']
                batch['config']['count']='2'
                with service.connect() as db:db.execute("UPDATE batches SET status='cancelled',config=? WHERE id=?",(json.dumps(batch['config']),batch['id']))
                archive=service.download(result['id']);self.assertTrue(archive.exists())
                privacy=PrivacyService(studio,service.vault);_,config,key=credentials(scope);session=viewer.set('synthetic-browser')
                try:
                    privacy.protect(scope,config,key,{'name':'Synthetic private folder'})
                    self.assertFalse(archive.exists())
                    item=service.image(result['id'],0)
                    self.assertTrue((service.context.outputs/item['output']).read_bytes().startswith(MAGIC))
                    self.assertTrue((root/'outputs'/item['asset']).read_bytes().startswith(MAGIC))
                    privacy.lock(scope)
                    hidden=service.history({})['items'][0]
                    self.assertTrue(hidden['locked']);self.assertNotIn('config',hidden)
                    with self.assertRaises(Locked):service.results({'id':result['id']})
                    with self.assertRaises(Locked):service.download(result['id'])
                    privacy.unlock(scope,key)
                    with self.assertRaisesRegex(ValueError,'PIN-Schutz'):service.call('resume',{'id':result['id']})
                    self.assertEqual(service.download(result['id']).media_type,'application/zip')
                finally:viewer.reset(session)

    def test_validation_rejects_invalid_parameters_and_keeps_installed_models_unchanged(self):
        with tempfile.TemporaryDirectory() as temporary:
            service,_,_,_,_=self.fixture(Path(temporary))
            for field,value in [('count',0),('count',True),('count','1e6'),('count',1.5),('steps',101),('size',13),('ratio','400:1')]:
                data=self.request();data[field]=value
                with self.assertRaises(ValueError):service.generate(data)
            self.assertEqual(service.history({})['items'],[])
            self.assertEqual(service.options()['models'][0]['id'],'moss-sft')


if __name__=='__main__':unittest.main()
