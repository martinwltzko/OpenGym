import json
import tempfile
import unittest
import wave
import zipfile
from pathlib import Path
from types import SimpleNamespace
from app.jobs import StudioJobs
from app.plugins import PluginManager

ROOT=Path(__file__).resolve().parents[1]
CSV=b'''Database,DialogueDatabase
---Actors---
Name,Description
Athena,
Player,
---Conversations---
Conversation 1,Harbor
entrytag,Actor,Description,Dialogue Text
Athena_1_1,Athena,,Hello there.
Athena_1_2,Athena,,Name: [name]
Player_1_3,Player,,Muted line.
'''


class Plugins(unittest.TestCase):
    def studio(self,root):
        settings=SimpleNamespace(preferences={},_save_preferences=lambda:None)
        import threading
        settings.lock=threading.RLock()
        return SimpleNamespace(settings=settings,models=SimpleNamespace(),jobs=StudioJobs(root/'job.json'),prepare_engine=lambda engine:None)

    def test_zip_discovery_is_lazy_and_disable_blocks_assets_and_calls(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'plugins').mkdir()
            manifest={'id':'example','name':'Example','version':'1','group':'chat','api_version':1,'entry':'backend.py','script':'ui.js'}
            with zipfile.ZipFile(root/'plugins/example.zip','w') as archive:
                archive.writestr('plugin.json',json.dumps(manifest))
                archive.writestr('backend.py','from pathlib import Path\nPath(__file__).with_name("executed").touch()\ndef create(context): return context\n')
                archive.writestr('ui.js','// example')
            manager=PluginManager(self.studio(root),root)
            self.assertFalse(manager.snapshot()[0]['enabled'])
            self.assertFalse((root/'data/plugin-cache').exists())
            with self.assertRaises(ValueError):manager.active('example')
            manager.toggle('example',True)
            self.assertTrue(list((root/'data/plugin-cache').rglob('executed')))
            self.assertEqual(manager.asset('example','ui.js').read_text(),'// example')
            with self.assertRaises(ValueError):manager.asset('example','backend.py')
            manager.toggle('example',False)
            with self.assertRaises(ValueError):manager.active('example')
            with zipfile.ZipFile(root/'plugins/bad.zip','w') as archive:
                archive.writestr('../escape.py','unsafe')
            with self.assertRaises(ValueError):PluginManager.inspect(root/'plugins/bad.zip')

    def test_replacing_zip_keeps_running_assets_and_service_until_disabled(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'plugins').mkdir()
            def package(version):
                manifest={'id':'example','name':'Example','version':version,'group':'chat','api_version':1,'entry':'backend.py','script':'ui.js'}
                with zipfile.ZipFile(root/'plugins/example.zip','w') as archive:
                    archive.writestr('plugin.json',json.dumps(manifest))
                    archive.writestr('backend.py',f'def create(context): return {version!r}\n')
                    archive.writestr('ui.js','// '+version)
            package('1');manager=PluginManager(self.studio(root),root);manager.toggle('example',True)
            package('2')
            self.assertEqual(manager.active('example')['service'],'1')
            self.assertEqual(manager.asset('example','ui.js').read_text(),'// 1')
            manager.toggle('example',False);manager.toggle('example',True)
            self.assertEqual(manager.active('example')['service'],'2')
            self.assertEqual(manager.asset('example','ui.js').read_text(),'// 2')

    def test_dialogue_batch_queue_delta_and_structured_zip_keep_flat_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'plugins').mkdir()
            import shutil
            shutil.copyfile(ROOT/'plugins/tts-dialogue.zip',root/'plugins/tts-dialogue.zip')
            studio=self.studio(root);manager=PluginManager(studio,root)
            class Engine:
                calls=0
                def installed(self):return True
                def unload(self):pass
                def generate(self,request,context):
                    self.calls+=1
                    output=root/'outputs/plugins'/request['output_plugin'];output.mkdir(parents=True,exist_ok=True)
                    for index,item in enumerate(request['batch_items']):
                        path=output/(str(self.calls)+'-'+str(index)+'.wav')
                        with wave.open(str(path),'wb') as stream:
                            stream.setparams((1,2,24000,0,'NONE','not compressed'));stream.writeframes(b'\x01\0'*2400)
                        metadata=dict(item,duration=.1)
                        path.with_suffix('.meta').write_text(json.dumps(metadata))
                        context.clip({'path':str(path),'metadata':metadata})
                    return {}
            engine=Engine();studio.models=SimpleNamespace(spec=lambda *args:{'id':'speech'},engine=lambda *args:engine)
            manager.toggle('tts-dialogue',True);service=manager.active('tts-dialogue')['service']
            imported=service.upload('voice.csv',CSV)
            data={'import':imported['import'],'model':'speech','language':'English','actors':{'Athena':{'mode':'preset','speaker':'Ryan'},'Player':{'mode':'mute'}},'replacements':{'[name]':['A','B']}}
            plan=service.call('plan',data)
            self.assertEqual(plan,{'total':3,'reused':0,'to_generate':3,'skipped':1})
            service.call('generate',data);studio.jobs.thread.join(10)
            self.assertEqual(studio.jobs.snapshot()['phase'],'completed')
            self.assertEqual(engine.calls,1)
            self.assertEqual(service.call('plan',data)['reused'],3)
            service.call('generate',data);studio.jobs.thread.join(10)
            self.assertEqual(engine.calls,1)
            record=service.history()[0]
            archive=service.download(record['id'])
            with zipfile.ZipFile(archive) as package:
                self.assertIn('manifest.csv',package.namelist())
                self.assertIn('manual_lines.csv',package.namelist())
                self.assertEqual(sum(name.endswith('.wav') for name in package.namelist()),3)
            self.assertFalse(any(path.is_dir() for path in (root/'outputs/plugins/tts-dialogue').iterdir()))
