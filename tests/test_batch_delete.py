"""Batch removal keeps shared assets and original files, and guards live work."""
import json
import stat
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.jobs import StudioJobs
from app.plugins import PluginManager

SOURCE=Path(__file__).resolve().parents[1]/'plugins/src/tts-dialogue'


class BatchDeletion(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);(self.root/'plugins').mkdir()
        with zipfile.ZipFile(self.root/'plugins/tts-dialogue.zip','w') as archive:
            for path in SOURCE.iterdir():
                if path.is_file():archive.write(path,path.name)
        settings=SimpleNamespace(preferences={},lock=threading.RLock(),_save_preferences=lambda:None)
        self.jobs=StudioJobs(self.root/'job.json')
        studio=SimpleNamespace(settings=settings,models=SimpleNamespace(),jobs=self.jobs,prepare_engine=lambda engine:None)
        manager=PluginManager(studio,self.root);manager.toggle('tts-dialogue',True)
        self.batch=manager.active('tts-dialogue')['service']
        self.import_id='a'*32
        self.original=self.root/'original.csv';self.original.write_text('Original external CSV')
        self.batch._path('imports',self.import_id,'.csv').write_text(self.original.read_text())
        self.batch.save(self.batch._path('imports',self.import_id),{'source_name':'voices.csv'})

    def record(self,identity='b'*32,files=('line.wav',),**extra):
        value={'id':identity,'import':self.import_id,'source_name':'voices.csv','created_at':1,
               'status':'completed','results':[{'file':name} for name in files],**extra}
        self.batch.save(self.batch._path('history',identity),value)
        return value

    def clip(self,owner='b'*32,name='line.wav'):
        path=self.batch.context.outputs/name;path.write_bytes(b'WAV test')
        path.with_suffix('.meta').write_text(json.dumps({'batch_id':owner}))
        return path

    def test_delete_removes_record_import_exports_and_orphan_clip_but_preserves_original(self):
        record=self.record();clip=self.clip();orphan=self.clip(name='orphan.wav')
        archive=self.batch.context.outputs/('batch-'+record['id']+'.zip');archive.write_bytes(b'zip')
        result=self.batch.call('delete',{'id':record['id']})
        self.assertTrue(result['import_deleted'])
        self.assertEqual(self.batch.history(),[])
        self.assertFalse(clip.exists());self.assertFalse(orphan.exists());self.assertFalse(archive.exists())
        self.assertEqual(list((self.batch.data/'imports').iterdir()),[])
        self.assertEqual(self.original.read_text(),'Original external CSV')

    def test_shared_import_and_audio_survive_until_last_batch_is_deleted(self):
        one=self.record();two=self.record('c'*32);clip=self.clip()
        first=self.batch.call('delete',{'id':one['id']})
        self.assertFalse(first['import_deleted']);self.assertEqual(first['retained_files'],1)
        self.assertTrue(clip.exists())
        self.batch.call('delete',{'id':two['id']})
        self.assertFalse(clip.exists());self.assertTrue(self.original.exists())

    def test_queued_reuse_reference_preserves_clip_even_before_results_are_published(self):
        one=self.record(job_id='completed-job');self.record('c'*32,files=(),reused_files=['line.wav'],job_id='queued-job')
        clip=self.clip()
        self.jobs.state['queue']=[{'id':'queued-job','model':'TTS Batch','prompt':'voices.csv'}]
        self.batch.call('delete',{'id':one['id']})
        self.assertTrue(clip.exists())
        self.jobs.state['queue']=[]
        self.batch.call('delete',{'id':'c'*32})
        self.assertFalse(clip.exists())

    def test_active_and_queued_batches_are_blocked_but_interrupted_record_is_deletable(self):
        record=self.record(job_id='job',status='running');clip=self.clip()
        for active in (True,False):
            self.jobs.state.update(active=active,id='job',queue=[] if active else [{'id':'job'}])
            self.assertFalse(self.batch.call('history',{})['items'][0]['can_delete'])
            with self.assertRaisesRegex(ValueError,'zuerst abbrechen'):
                self.batch.call('delete',{'id':record['id']})
            self.assertTrue(clip.exists())
        self.jobs.state.update(active=False,queue=[])
        self.assertTrue(self.batch.call('history',{})['items'][0]['can_delete'])
        self.batch.call('delete',{'id':record['id']})

    def test_traversal_invalid_id_and_reparse_point_are_rejected_before_any_deletion(self):
        record=self.record(files=('../outside.wav',));clip=self.clip()
        with self.assertRaises(ValueError):self.batch.call('delete',{'id':record['id']})
        with self.assertRaises(ValueError):self.batch.call('delete',{'id':'../outside'})
        self.record()
        original_lstat=Path.lstat
        def linked(path,*args,**kwargs):
            if path==self.batch.data/'imports':
                return SimpleNamespace(st_mode=stat.S_IFDIR,st_file_attributes=0x400)
            return original_lstat(path,*args,**kwargs)
        with patch.object(Path,'lstat',linked):
            with self.assertRaisesRegex(ValueError,'Verknüpfte'):
                self.batch.call('delete',{'id':record['id']})
        self.assertTrue(clip.exists());self.assertTrue(self.original.exists())
        self.assertTrue(self.batch._path('history',record['id']).exists())


if __name__=='__main__':unittest.main()
