import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from app.gallery_groups import GalleryGroups
from app.jobs import StudioJobs
from app.spaces import snapshot
from app.thumbnails import ThumbnailService, ThumbnailStore, voice_identity


class Engine:
    def __init__(self, outputs):
        self.outputs, self.calls, self.unloaded = outputs, 0, 0
        self.gate = None
        self.fail = False
    def installed(self): return True
    def validate(self, request): pass
    def unload(self): self.unloaded += 1
    def generate(self, request, progress, preview=None):
        self.calls += 1
        if self.gate: self.gate.wait(3)
        progress(.5, desc='Generating')
        if self.fail: raise RuntimeError('test failure')
        image = self.outputs / 'MOSS' / f'cover-{self.calls}.png'
        image.parent.mkdir(parents=True, exist_ok=True)
        Image.new('RGB', (512,512), '#8855cc').save(image)
        image.with_suffix('.meta').write_text('{}')
        return [str(image)], str(image.with_suffix('.meta')), 'Complete'


class Thumbnails(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.outputs = self.root/'outputs'
        self.output_patch = patch('app.paths.OUTPUTS',self.outputs)
        self.output_patch.start();self.addCleanup(self.output_patch.stop)
        self.space_patch = patch('app.spaces.OUTPUTS',self.outputs)
        self.space_patch.start();self.addCleanup(self.space_patch.stop)
        self.store = ThumbnailStore(self.root/'data.sqlite3',self.outputs)
        self.engine = Engine(self.outputs)
        self.jobs = StudioJobs(self.root/'jobs.json')
        self.studio = SimpleNamespace(jobs=self.jobs,prepare_engine=lambda engine:None,
            models=SimpleNamespace(spec=lambda *args:{'id':'test-image','label':'Test image'},engine=lambda *args:self.engine))
        self.service = ThumbnailService(self.studio,self.store)
        self.addCleanup(self.finish)

    def finish(self):
        if self.engine.gate:self.engine.gate.set()
        if self.jobs.thread:self.jobs.thread.join(5)

    def audio(self, identity='ACE-Step/track.wav', **metadata):
        path=self.outputs/identity;path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(b'wav')
        path.with_suffix('.meta').write_text(json.dumps({'parameters':{'mode':'music','prompt':'Warm jazz piano'},**metadata}))
        return path

    def picture(self, identity='MOSS/original.png', size=(1200,600)):
        path=self.outputs/identity;path.parent.mkdir(parents=True,exist_ok=True)
        Image.new('RGB',size,'#225588').save(path);path.with_suffix('.meta').write_text('{}')
        return path

    def test_image_preview_is_opt_in_preserves_original_and_does_not_load_model(self):
        path=self.picture();before=path.read_bytes()
        items=[{'id':'MOSS/original.png'}]
        self.service.decorate(items)
        self.assertIsNone(items[0]['thumbnail'])
        self.assertFalse(self.store.directory.exists())
        result=self.service.create(items[0]['id'])
        self.assertFalse(result['queued'])
        token=result['thumbnail']['url'].rsplit('/',1)[1]
        thumbnail,_=self.store.file(token)
        with Image.open(thumbnail) as image:self.assertEqual(image.size,(512,256))
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(self.engine.calls,0)
        self.assertFalse(self.jobs.snapshot()['active'])
        self.store.remove(items[0]['id'])
        self.assertTrue(path.exists());self.assertFalse(thumbnail.exists())

    def test_audio_cover_uses_queue_and_selected_provider_without_changing_audio_metadata(self):
        path=self.audio();before=path.with_suffix('.meta').read_bytes()
        self.service.create('ACE-Step/track.wav','test-image')
        self.jobs.thread.join(5)
        self.assertEqual(self.jobs.snapshot()['phase'],'completed')
        row=self.store.records()['ACE-Step/track.wav']
        self.assertEqual(row['status'],'ready');self.assertEqual(row['model'],'test-image')
        self.assertEqual(self.engine.calls,1)
        # Successful image jobs use StudioJobs' shared idle-release policy.
        self.assertEqual(self.engine.unloaded,0)
        self.assertEqual(path.with_suffix('.meta').read_bytes(),before)
        self.assertEqual(len(list(self.store.directory.glob('*.webp'))),1)

    def test_repeated_clicks_share_running_job_and_failure_keeps_previous_cover(self):
        self.audio();self.engine.gate=threading.Event()
        first=self.service.create('ACE-Step/track.wav')
        second=self.service.create('ACE-Step/track.wav')
        self.assertEqual(first['job']['id'],second['job']['id'])
        self.engine.gate.set();self.jobs.thread.join(5)
        saved=self.store.records()['ACE-Step/track.wav']['file']
        self.engine.fail=True
        with self.assertLogs(level='ERROR'):
            self.service.create('ACE-Step/track.wav');self.jobs.thread.join(5)
        row=self.store.records()['ACE-Step/track.wav']
        self.assertEqual(row['status'],'failed');self.assertEqual(row['file'],saved)
        self.assertTrue((self.store.directory/saved).exists())

    def test_queued_cover_can_be_cancelled_without_loading_image_model(self):
        self.audio();gate=threading.Event()
        self.jobs.start('Other','',0,lambda context:gate.wait(3),lambda:None)
        result=self.service.create('ACE-Step/track.wav')
        identity=result['job']['submission']['id']
        self.jobs.cancel(identity)
        self.assertEqual(self.store.records()['ACE-Step/track.wav']['status'],'cancelled')
        gate.set();self.jobs.thread.join(5)
        self.assertEqual(self.engine.calls,0)
        self.assertFalse(self.store.directory.exists())

    def test_private_audio_cover_is_encrypted_before_publication_and_inherits_folder_scope(self):
        import io
        from app.privacy import get_vault
        from app.privacy.crypto import MAGIC
        from app.privacy.vault import viewer
        from test_privacy import credentials
        audio=self.audio();vault=get_vault(self.root);scope='space:'+'e'*32
        _,config,key=credentials(scope);vault.create(scope,config)
        session=viewer.set('fixture-browser')
        try:
            vault.grant(scope,key);vault.encrypt_file(audio,scope);vault.encrypt_file(audio.with_suffix('.meta'),scope)
            def generate_owned(request,progress,preview=None,owner=None):
                self.assertEqual(owner['scope'],scope)
                image=self.outputs/'MOSS/private-cover.png';image.parent.mkdir(exist_ok=True)
                pixels=io.BytesIO();Image.new('RGB',(3,3),'red').save(pixels,format='PNG')
                vault.write(image,scope,pixels.getvalue(),'image/png')
                vault.write(image.with_suffix('.meta'),scope,b'{}','application/json')
                return [str(image)],str(image.with_suffix('.meta')),'Complete'
            self.engine.generate_owned=generate_owned
            result=self.service.create('ACE-Step/track.wav');self.jobs.thread.join(5)
            self.assertEqual(self.jobs.snapshot()['phase'],'completed')
            row=self.store.records()['ACE-Step/track.wav']
            for path in (self.store.directory/row['file'],self.outputs/row['cover']):
                self.assertTrue(path.read_bytes().startswith(MAGIC))
                self.assertEqual(vault.scope_for(path),scope)
            self.assertEqual(vault.job_scope(result['job']['id']),scope)
            self.assertEqual(self.engine.calls,0)
        finally:viewer.reset(session)

    def test_speech_inherits_speaker_portrait_without_creating_thumbnail_or_job(self):
        portrait=self.picture('Qwen-Image/ryan.png')
        contact={'id':'preset-Ryan','name':'Ryan','portrait':{'model':'Qwen-Image','file':portrait.name}}
        item={'id':'TTS/line.wav','voice_contact':'preset-Ryan'}
        self.service.decorate([item],contacts={'preset-Ryan':contact})
        self.assertEqual(item['thumbnail']['origin'],'speaker')
        self.assertTrue(item['thumbnail']['url'].startswith('/api/media/Qwen-Image/ryan.png'))
        self.assertEqual(item['speaker_name'],'Ryan')
        self.assertFalse(self.store.directory.exists());self.assertEqual(self.engine.calls,0)
        self.assertEqual(voice_identity({'mode':'design','speaker':None}),None)
        self.assertEqual(voice_identity({'mode':'clone','reference':'C:/voices/'+'a'*32+'.wav'}),'a'*32)

    def test_speech_filter_includes_clone_and_unassigned_and_filters_inside_groups(self):
        for name,speaker,mode in [('one','Ryan','preset'),('two','Vivian','preset'),('design',None,'design')]:
            self.audio('TTS/'+name+'.wav',schema='opengym.voice.v1',text='Hello',duration=1,speaker=speaker,mode=mode)
        groups=GalleryGroups(self.root/'data.sqlite3')
        group=groups.combine('TTS/one.wav','TTS/two.wav')['id']
        audio=SimpleNamespace(clips=lambda:[])
        data=snapshot('speech',group,audio,groups,str,thumbnails=self.service,speaker='preset-Ryan')
        self.assertEqual([item['id'] for item in data['items']],['TTS/one.wav'])
        self.assertEqual({s['id'] for s in data['speakers']},{'preset-Ryan','preset-Vivian','unassigned'})
        self.assertEqual(sum(s['count'] for s in data['speakers']),3)

    def test_thumbnail_paths_and_missing_assets_are_rejected(self):
        self.picture();self.service.create('MOSS/original.png')
        for identity in ['../secret.png','MOSS/../original.png',None]:
            with self.assertRaises(ValueError):self.service.create(identity)
        for token in ['../original.png','x.webp','a'*64+'-'+'b'*12+'.webp']:
            with self.assertRaises(ValueError):self.store.file(token)
        token=self.store.records()['MOSS/original.png']['file']
        (self.outputs/'MOSS/original.png').unlink()
        with self.assertRaises(ValueError):self.store.file(token)


if __name__ == '__main__':unittest.main()
