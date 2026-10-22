import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from app.chat import ChatService
from app.chat_assets import ChatAssets
from app.gallery_groups import GalleryGroups
from app.jobs import StudioJobs
from app import output_store


class ChatAssetDeletion(unittest.TestCase):
    def image(self,root,name,scope=None,token=None):
        path=root/'outputs/MOSS'/name;path.parent.mkdir(parents=True,exist_ok=True)
        Image.new('RGB',(2,2),'red').save(path)
        record={'owner':{'scope':scope,'token':token}} if scope else {}
        path.with_suffix('.meta').write_text(json.dumps(record),encoding='utf-8')
        return path

    def test_deletes_original_copy_memory_preview_and_only_owned_group_members(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);identity='a'*32;token='b'*32;scope='roleplay:'+identity
            exports=root/'outputs/plugins/roleplay';exports.mkdir(parents=True)
            original=self.image(root,'owned.png',scope,token);other=self.image(root,'other.png')
            copy=exports/(token+'.png');copy.write_bytes(original.read_bytes())
            copy.with_suffix('.meta').write_text(json.dumps({'source':'MOSS/owned.png'}),encoding='utf-8')
            memory=exports/(identity+'.memory.json');memory.write_text('{}',encoding='utf-8')
            groups=GalleryGroups(root/'data/opengym.sqlite3')
            with patch('app.paths.OUTPUTS',root/'outputs'):
                group=groups.assign_chat(scope,'Story','MOSS/owned.png')
            with groups.store.connect() as db:
                db.execute('INSERT INTO gallery_members VALUES (?,?)',('MOSS/other.png',group))
            cache=root/'inference/MOSS/cache/live-previews'/token;cache.mkdir(parents=True)
            (cache/'frame.jpg').write_bytes(b'preview')
            jobs=StudioJobs(root/'job.json')
            jobs.state['results']={'roleplay':{'images':[str(copy)],'files':[str(copy),str(memory)]}}
            chat={'messages':[{'requests':[{'id':token,'asset':'MOSS/owned.png'}]}]}
            self.assertEqual(ChatAssets(root,exports,scope).delete(chat,jobs),1)
            for path in (original,original.with_suffix('.meta'),copy,copy.with_suffix('.meta'),memory,cache):self.assertFalse(path.exists(),path)
            self.assertTrue(other.is_file());self.assertEqual(jobs.state['results'],{})
            self.assertEqual(groups.snapshot()[0]['images'],['MOSS/other.png'])
            self.assertEqual(ChatAssets(root,exports,scope).delete(chat,jobs),1)  # retries are harmless

    def test_owned_publication_is_found_even_before_attachment_or_grouping(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);exports=root/'outputs/Qwen';exports.mkdir(parents=True)
            source=root/'source.png';Image.new('RGB',(2,2)).save(source)
            scope='chat:'+'a'*32;token='b'*32
            with patch.object(output_store,'OUTPUT_ROOT',root/'outputs'):
                image,meta=output_store.publish_image(source,'MOSS',{},owner=ChatAssets.owner(scope,token))
            self.assertIn(token,Path(image).name)
            chat={'messages':[{'requests':[{'id':token}]}]}
            ChatAssets(root,exports,scope).delete(chat)
            self.assertFalse(Path(image).exists());self.assertFalse(Path(meta).exists())
            self.assertTrue(source.exists())

    def test_normal_chat_delete_removes_files_and_cannot_cancel_another_chat_job(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);jobs=StudioJobs(root/'job.json');engine=SimpleNamespace(installed=lambda:True)
            service=ChatService(jobs,lambda:None,root,engine);identity=service.current;token='b'*32
            source=self.image(root,'owned.png');copy=service.directory/(token+'.png');copy.write_bytes(b'image')
            service.conversations[identity]['messages']=[{'role':'assistant','content':'Image','requests':[{'id':token,'asset':'MOSS/owned.png'}]}]
            service._save(identity);service.active_conversation=identity;service.active_job='older-job'
            gate=threading.Event()
            jobs.start('Roleplay','Another chat',0,lambda job:gate.wait(2),lambda:None,kind='chat')
            try:
                service.delete(identity)
                self.assertTrue(jobs.state['active']);self.assertFalse(jobs.cancelled.is_set())
                self.assertNotIn(identity,service.store.load());self.assertIn(identity,service.store.deleted())
                self.assertFalse(copy.exists());self.assertFalse(source.exists())
                self.assertFalse((service.directory/(identity+'.meta')).exists())
            finally:gate.set();jobs.thread.join(3)

    def test_delete_waits_for_late_owned_result_and_prevents_resurrection(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);jobs=StudioJobs(root/'job.json');started=threading.Event()
            engine=SimpleNamespace(installed=lambda:True)
            service=ChatService(jobs,lambda:None,root,engine);identity=service.current;token='b'*32
            scope='chat:'+identity;row={'id':token,'status':'running'}
            service.conversations[identity]['messages']=[{'role':'assistant','content':'Image','requests':[row]}]
            def late(job):
                started.set();job.cancelled.wait(2)
                with patch.object(output_store,'OUTPUT_ROOT',root/'outputs'):
                    output_store.publish_image(Image.new('RGB',(2,2)),'MOSS',{},owner=ChatAssets.owner(scope,token))
                service._changed(identity)
            result=jobs.start('Picture','Owned',0,late,lambda:None)
            row['job_id']=result['id'];started.wait(2)
            service.delete(identity)
            self.assertEqual(list((root/'outputs/MOSS').glob('*_'+token+'_*')),[])
            self.assertNotIn(identity,service.conversations);self.assertNotIn(identity,service.store.load())

    def test_cross_scope_claims_do_not_remove_another_chats_image(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);exports=root/'outputs/Qwen';exports.mkdir(parents=True)
            scope='chat:'+'a'*32;other_scope='chat:'+'c'*32
            other=self.image(root,'foreign.png')
            with patch('app.paths.OUTPUTS',root/'outputs'):
                GalleryGroups(root/'data/opengym.sqlite3').assign_chat(other_scope,'Other','MOSS/foreign.png')
            ChatAssets(root,exports,scope).delete({'messages':[{'requests':[{'asset':'MOSS/foreign.png'}]}]})
            self.assertTrue(other.exists())

