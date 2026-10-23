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
            def installed(self):return True
            def unload(self):self.released+=1
            def validate(self,request):
                test.assertEqual(request['num_images'],1)
                test.assertEqual(request['width']%16,0);test.assertEqual(request['height']%16,0)
            def generate(self,request,progress,preview=None):
                if self.hook:self.hook()
                progress((1,request['steps']),desc='Sampling')
                calls.append(dict(request));folder=root/'outputs/MOSS';folder.mkdir(parents=True,exist_ok=True)
                target=folder/f'test-{len(calls)}.png';Image.new('RGB',(2,2),'green').save(target)
                target.with_suffix('.meta').write_text(json.dumps({'parameters':request}),encoding='utf-8')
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
