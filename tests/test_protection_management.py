"""Every conversation and asset here is disposable, synthetic test data."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image

from app.privacy import get_vault
from app.privacy.vault import viewer
import test_privacy as chat_fixtures
from test_privacy import credentials
import test_folder_privacy as folder_fixtures


class ProtectionManagement(unittest.TestCase):
    def fixture(self,root):return chat_fixtures.PrivateConversations().fixture(root)

    def test_name_is_required_and_public_while_contents_stay_locked(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);vault,chat,privacy=self.fixture(root);scope='chat:'+chat.current
            _,config,key=credentials(scope);session=viewer.set('fixture')
            try:
                for value in (None,{}, {'name':None},{'name':' '},{'name':'x'*81}):
                    with self.assertRaises(ValueError):privacy.protect(scope,config,key,value)
                    self.assertFalse(vault.protected(scope))
                privacy.protect(scope,config,key,{'name':'Public notebook'})
                privacy.lock(scope)
                self.assertEqual(vault.public(scope)['public_name'],'Public notebook')
                self.assertEqual(chat.snapshot()['messages'],[])
                self.assertEqual(chat.snapshot()['conversations'][0]['title'],'Public notebook')
                privacy.unlock(scope,key)
                privacy.presentation(scope,{'name':'Updated notebook'})
                privacy.lock(scope)
                self.assertEqual(chat.snapshot()['conversations'][0]['title'],'Updated notebook')
            finally:viewer.reset(session)

    def test_three_failed_attempts_are_durable_and_success_resets_the_counter(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);vault,chat,privacy=self.fixture(root);identity=chat.current;scope='chat:'+identity
            _,config,key=credentials(scope);session=viewer.set('fixture')
            try:
                original=root/'outputs/MOSS/own-fixture.png';original.parent.mkdir(parents=True)
                Image.new('RGB',(2,2),'red').save(original);original.with_suffix('.meta').write_text('{}')
                chat.conversations[identity]['messages']=[{'role':'user','content':'ONLY SYNTHETIC','requests':[{'asset':'MOSS/own-fixture.png'}]}]
                cache=root/'inference/MOSS/cache/live-previews'/('b'*32);cache.mkdir(parents=True);(cache/'own.jpg').write_bytes(b'fixture')
                vault.register_cache(cache,scope)
                unrelated=root/'outputs/MOSS/unrelated-fixture.png';Image.new('RGB',(2,2),'green').save(unrelated)
                privacy.protect(scope,config,key,{'name':'Disposable notebook'});privacy.lock(scope)
                self.assertEqual(privacy.failure(scope)['remaining'],2)
                self.assertEqual(privacy.failure(scope)['remaining'],1)
                self.assertTrue(vault.protected(scope))
                privacy.unlock(scope,key)
                self.assertEqual(vault.public(scope)['attempts_remaining'],3)
                privacy.lock(scope)
                for remaining in (2,1):self.assertEqual(privacy.failure(scope)['remaining'],remaining)
                # The third request can arrive from a different browser after a restart.
                from app.privacy.service import PrivacyService
                reopened=PrivacyService(privacy.studio,get_vault(root))
                self.assertEqual(reopened.failure(scope),{'deleted':True,'remaining':0})
                self.assertNotIn(identity,chat.conversations)
                self.assertFalse(original.exists());self.assertFalse(original.with_suffix('.meta').exists());self.assertTrue(unrelated.exists());self.assertFalse(cache.exists())
                self.assertFalse(vault.protected(scope))
                self.assertFalse((chat.directory/(identity+'.meta')).exists())
                self.assertTrue(reopened.failure(scope)['deleted'])
            finally:viewer.reset(session)

    def test_locked_folder_deletion_removes_only_its_files_and_keeps_other_work(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            with patch('app.paths.OUTPUTS',root/'outputs'):
                vault,privacy,groups,identity,images=folder_fixtures.PrivateFolders().fixture(root)
                scope='space:'+identity;_,config,key=credentials(scope);session=viewer.set('fixture')
                unrelated=root/'outputs/Qwen-Image/keep.png';Image.new('RGB',(2,2),'green').save(unrelated)
                try:
                    privacy.protect(scope,config,key,{'name':'Disposable folder'});privacy.lock(scope)
                    gate=threading.Event();privacy.studio.jobs.start('Other','Keep this task',0,lambda job:gate.wait(4),lambda:None)
                    try:
                        result=privacy.delete(scope)
                        self.assertTrue(result['deleted']);self.assertTrue(privacy.studio.jobs.snapshot()['active'])
                        self.assertTrue(unrelated.exists());self.assertFalse(vault.protected(scope))
                        self.assertFalse(any(folder['id']==identity for folder in groups.snapshot()))
                        for path in images:
                            self.assertFalse(path.exists());self.assertFalse(path.with_suffix('.meta').exists())
                    finally:gate.set();privacy.studio.jobs.thread.join(5)
                finally:viewer.reset(session)

    def test_public_cover_is_opt_in_queued_and_does_not_use_transcript(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);vault,chat,privacy=self.fixture(root);scope='chat:'+chat.current;calls=[]
            class Engine:
                def installed(self):return True
                def validate(self,request):pass
                def unload(self):pass
                def generate(self,request,progress,preview=None):
                    calls.append(request['prompt']);path=root/'outputs/MOSS/cover-fixture.png';path.parent.mkdir(parents=True)
                    Image.new('RGB',(12,12),'blue').save(path);path.with_suffix('.meta').write_text('{}')
                    return [str(path)],str(path.with_suffix('.meta')),'Done'
            engine=Engine();privacy.studio.prepare_engine=lambda engine:None
            privacy.studio.models=SimpleNamespace(spec=lambda *args:{'id':'test'},engine=lambda *args:engine)
            _,config,key=credentials(scope);session=viewer.set('fixture')
            try:
                privacy.protect(scope,config,key,{'name':'Public notebook'})
                self.assertEqual(calls,[])
                privacy.presentation(scope,{'name':'Public notebook','prompt':'A blue star','generate_cover':True})
                privacy.studio.jobs.thread.join(5)
                self.assertEqual(privacy.studio.jobs.snapshot()['phase'],'completed')
                privacy.lock(scope);label=vault.public(scope)
                self.assertEqual(label['cover_status'],'ready');self.assertTrue(label['cover_url'].startswith('/api/privacy/covers/'))
                path=privacy.management.cover_file(label['cover_file'])
                with Image.open(path) as cover:self.assertEqual(cover.format,'WEBP')
                self.assertEqual(len(calls),1);self.assertIn('A blue star',calls[0])
                self.assertFalse((root/'outputs/MOSS/cover-fixture.png').exists())
                chat.delete(chat.current)
                self.assertFalse(path.exists())
            finally:viewer.reset(session)

    def test_http_attempts_delete_only_the_selected_locked_chat_and_images(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from app import api
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);vault,chat,privacy=self.fixture(root);identity=chat.current;scope='chat:'+identity
            path=root/'outputs/MOSS/http-own-fixture.png';path.parent.mkdir(parents=True)
            Image.new('RGB',(2,2),'red').save(path);path.with_suffix('.meta').write_text('{}')
            chat.conversations[identity]['messages']=[{'role':'user','content':'SYNTHETIC','requests':[{'asset':'MOSS/http-own-fixture.png'}]}]
            _,config,key=credentials(scope)
            with patch.object(api,'ROOT',root/'inference/MOSS'),patch.object(api,'OUTPUTS',root/'outputs'),patch('app.paths.OUTPUTS',root/'outputs'),patch('app.resources.ResourceMonitor',return_value=SimpleNamespace(snapshot=lambda:{})):
                app=FastAPI();app.include_router(api.router(privacy.studio))
                with TestClient(app) as browser:
                    browser.post('/opengym/privacy/session/reset',json={})
                    data={'scope':scope,'config':config,'key':key}
                    self.assertEqual(browser.post('/opengym/privacy/protect',json=data).status_code,400)
                    data['presentation']={'name':'Public test notebook'}
                    self.assertEqual(browser.post('/opengym/privacy/protect',json=data).status_code,200)
                    browser.post('/opengym/privacy/lock',json={'scope':scope})
                    self.assertEqual(browser.get('/opengym/media/MOSS/http-own-fixture.png').status_code,423)
                    for remaining in (2,1,0):
                        response=browser.post('/opengym/privacy/failure',json={'scope':scope})
                        self.assertEqual(response.status_code,200,response.text)
                        self.assertEqual(response.json()['remaining'],remaining)
                    self.assertFalse(path.exists());self.assertNotIn(identity,chat.conversations)
                    self.assertEqual(browser.get('/opengym/media/MOSS/http-own-fixture.png').status_code,404)
                    identity=chat.current;scope='chat:'+identity;_,config,key=credentials(scope)
                    data={'scope':scope,'config':config,'key':key,'presentation':{'name':'Delete without PIN'}}
                    self.assertEqual(browser.post('/opengym/privacy/protect',json=data).status_code,200)
                    browser.post('/opengym/privacy/lock',json={'scope':scope})
                    self.assertEqual(browser.post('/opengym/chat/delete',json={'id':identity}).status_code,200)
                    self.assertNotIn(identity,chat.conversations)

    def test_cancel_queued_cover_when_locked_chat_is_deleted(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);vault,chat,privacy=self.fixture(root);scope='chat:'+chat.current
            engine=SimpleNamespace(installed=lambda:True,validate=lambda request:None,unload=lambda:None)
            privacy.studio.models=SimpleNamespace(spec=lambda *args:{'id':'test'},engine=lambda *args:engine)
            _,config,key=credentials(scope);session=viewer.set('fixture');gate=threading.Event()
            try:
                privacy.protect(scope,config,key,{'name':'Disposable notebook'})
                privacy.studio.jobs.start('Other','Keep',0,lambda job:gate.wait(4),lambda:None)
                privacy.presentation(scope,{'name':'Disposable notebook','generate_cover':True})
                self.assertEqual(len(privacy.studio.jobs.snapshot()['queue']),1)
                privacy.lock(scope);chat.delete(chat.current)
                self.assertEqual(privacy.studio.jobs.snapshot()['queue'],[])
                self.assertTrue(privacy.studio.jobs.snapshot()['active'])
            finally:
                gate.set();privacy.studio.jobs.thread.join(5);viewer.reset(session)


if __name__=='__main__':unittest.main()
