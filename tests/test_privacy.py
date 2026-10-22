"""Only synthetic conversations and two-pixel images are used in these tests."""
import importlib.util
import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from PIL import Image

from app.chat import ChatService
from app.chat_assets import ChatAssets
from app.gallery_groups import GalleryGroups
from app.jobs import StudioJobs
from app.privacy import get_vault
from app.privacy.crypto import MAGIC,b64,header,open_envelope,seal
from app.privacy.service import PrivacyService
from app.privacy.vault import Locked,Vault,viewer
from app.thumbnails import ThumbnailStore
from app import output_store


def credentials(scope,key=None):
    key=key or rsa.generate_private_key(public_exponent=65537,key_size=2048)
    private=key.private_bytes(serialization.Encoding.DER,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())
    public=key.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
    salt=os.urandom(16);nonce=os.urandom(12)
    pin_key=PBKDF2HMAC(algorithm=hashes.SHA256(),length=32,salt=salt,iterations=600000).derive(b'fixture-passphrase')
    config={'public_key':b64(public),'salt':b64(salt),'nonce':b64(nonce),'iterations':600000,
        'scheme':'PBKDF2-SHA256/AES-256-GCM/RSA-OAEP-256',
        'wrapped_private':b64(AESGCM(pin_key).encrypt(nonce,private,('OpenGym PIN 1:'+scope).encode()))}
    return key,config,b64(private)


class PrivateConversations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.rsa=rsa.generate_private_key(public_exponent=65537,key_size=2048)

    def fixture(self,root):
        vault=get_vault(root);jobs=StudioJobs(root/'job.json')
        engine=SimpleNamespace(installed=lambda:True,model_name='Fixture',model_label='Fixture')
        service=ChatService(jobs,lambda:None,root,engine,privacy=vault)
        studio=SimpleNamespace(chat=service,jobs=jobs)
        privacy=PrivacyService(studio,vault);studio.privacy=privacy
        return vault,service,privacy

    def test_authenticated_envelopes_bind_key_scope_mime_and_content(self):
        scope='chat:'+'a'*32;key,config,_=credentials(scope,self.rsa)
        raw=seal(b'only synthetic pixels',scope,config['public_key'],'image/png')
        self.assertTrue(raw.startswith(MAGIC));self.assertNotIn(b'synthetic pixels',raw)
        self.assertEqual(open_envelope(raw,scope,key),b'only synthetic pixels')
        with self.assertRaises(ValueError):open_envelope(raw,'roleplay:'+'a'*32,key)
        other=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        with self.assertRaises(ValueError):open_envelope(raw,scope,other)
        damaged=bytearray(raw);damaged[-1]^=1
        with self.assertRaises(ValueError):open_envelope(bytes(damaged),scope,key)
        damaged=raw.replace(b'image/png',b'image/gif')
        with self.assertRaises(ValueError):open_envelope(damaged,scope,key)
        for malformed in (b'PNG',MAGIC+b'\xff'*4,MAGIC+b'\0'*4):
            with self.assertRaises(ValueError):header(malformed)

    def test_protect_migrates_chat_original_copy_metadata_thumbnail_and_preview(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);vault,chat,privacy=self.fixture(root);identity=chat.current;scope='chat:'+identity;token='b'*32
            original=root/'outputs/MOSS/fixture.png';original.parent.mkdir(parents=True)
            Image.new('RGB',(2,2),'green').save(original)
            original.with_suffix('.meta').write_text(json.dumps({'parameters':{'prompt':'SYNTHETIC_SECRET'}}))
            copy=chat.directory/(token+'.png');copy.write_bytes(original.read_bytes());copy.with_suffix('.meta').write_text(json.dumps({'source':'MOSS/fixture.png'}))
            chat.conversations[identity].update(title='SYNTHETIC_SECRET',messages=[{'role':'user','content':'SYNTHETIC_SECRET','requests':[{'id':token,'asset':'MOSS/fixture.png'}]}])
            chat._save(identity)
            preview=root/'inference/MOSS/cache/live-previews'/token;preview.mkdir(parents=True);(preview/'frame.jpg').write_bytes(b'old preview')
            with patch('app.paths.OUTPUTS',root/'outputs'):
                groups=GalleryGroups(root/'data/opengym.sqlite3');group=groups.assign_chat(scope,'SYNTHETIC_SECRET','MOSS/fixture.png')
                thumbnails=ThumbnailStore(root/'data/opengym.sqlite3',root/'outputs');thumb=thumbnails.save('MOSS/fixture.png',original)
                thumb_path=root/'outputs/thumbnails'/Path(thumb['url']).name
                key,config,encoded=credentials(scope,self.rsa);session=viewer.set('browser-a')
                try:
                    privacy.protect(scope,config,encoded,{'name':'Protected fixture'})
                    paths=[original,original.with_suffix('.meta'),copy,copy.with_suffix('.meta'),chat.directory/(identity+'.meta'),chat.directory/(identity+'.md'),thumb_path]
                    for path in paths:
                        self.assertTrue(path.read_bytes().startswith(MAGIC),path)
                        self.assertNotIn(b'SYNTHETIC_SECRET',path.read_bytes())
                    self.assertFalse(preview.exists());self.assertNotIn(b'SYNTHETIC_SECRET',chat.store.path.read_bytes())
                    self.assertEqual(chat.snapshot(identity)['messages'][0]['content'],'SYNTHETIC_SECRET')
                    self.assertEqual(groups.snapshot()[0]['name'],'Geschützter Chat')
                    private_thumb=thumbnails.save('MOSS/fixture.png',original)
                    self.assertIn('private=',private_thumb['url'])
                    private_path=root/'outputs/thumbnails'/Path(private_thumb['url'].split('?')[0]).name
                    self.assertTrue(private_path.read_bytes().startswith(MAGIC))
                    other=viewer.set('browser-b')
                    try:
                        self.assertTrue(chat.snapshot(identity)['locked']);self.assertEqual(chat.snapshot(identity)['messages'],[])
                        with self.assertRaises(Locked):vault.read(original)
                        self.assertTrue(vault.protected(scope))  # Deletion without PIN is exercised separately.
                        self.assertEqual(privacy.index()['files'],[])
                        self.assertEqual(chat.snapshot(identity)['conversations'][0]['title'],'Protected fixture')
                    finally:viewer.reset(other)
                    privacy.lock(scope);self.assertTrue(chat.conversations[identity]['_private_locked'])
                    privacy.unlock(scope,encoded)
                    self.assertEqual(chat.conversations[identity]['title'],'SYNTHETIC_SECRET')
                    self.assertTrue(vault.read(original).startswith(b'\x89PNG'))
                    # A restart loads no cleartext transcript into the locked record.
                    restored=ChatService(chat.jobs,lambda:None,root,chat.engine,privacy=vault)
                    self.assertTrue(restored.conversations[identity]['_private_locked']);self.assertEqual(restored.conversations[identity]['messages'],[])
                    chat.delete(identity)
                    for path in [original,copy,private_path,chat.directory/(identity+'.meta')]:self.assertFalse(path.exists(),path)
                    self.assertFalse(vault.protected(scope))
                finally:viewer.reset(session)

    def test_scope_keys_are_not_persisted_and_grants_expire_per_browser(self):
        with tempfile.TemporaryDirectory() as temp:
            vault=Vault(Path(temp));scope='chat:'+'c'*32;_,config,encoded=credentials(scope,self.rsa);vault.create(scope,config)
            token=viewer.set('one')
            try:
                vault.grant(scope,encoded);self.assertTrue(vault.allowed(scope))
                other=viewer.set('two')
                try:self.assertFalse(vault.allowed(scope))
                finally:viewer.reset(other)
                with patch('app.privacy.vault.time.monotonic',return_value=time.monotonic()+901):self.assertFalse(vault.allowed(scope))
                self.assertFalse(Vault(Path(temp)).allowed(scope))
                self.assertNotIn(encoded[:100].encode(),vault.path.read_bytes())
            finally:viewer.reset(token)

    def test_public_only_image_publication_never_writes_plaintext_png_or_meta(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);scope='chat:'+'d'*32;vault=get_vault(root);key,config,_=credentials(scope,self.rsa);vault.create(scope,config)
            image=Image.new('RGB',(2,2),'blue')
            with patch.object(output_store,'OUTPUT_ROOT',root/'outputs'):
                saved,sidecar=output_store.publish_image(image,'MOSS',{'prompt':'PRIVATE_FIXTURE'},owner=ChatAssets.owner(scope,'e'*32))
            for path in (Path(saved),Path(sidecar)):
                raw=path.read_bytes();self.assertTrue(raw.startswith(MAGIC));self.assertNotIn(b'PRIVATE_FIXTURE',raw)
            self.assertTrue(open_envelope(Path(saved).read_bytes(),scope,key).startswith(b'\x89PNG'))
            self.assertEqual(list((root/'outputs/MOSS').glob('*.tmp')),[])

    def test_unprotect_requires_unlock_then_intentionally_restores_plaintext(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);vault,chat,privacy=self.fixture(root);scope='chat:'+chat.current
            _,config,encoded=credentials(scope,self.rsa);token=viewer.set('one')
            try:
                privacy.protect(scope,config,encoded,{'name':'Protected fixture'});privacy.lock(scope)
                with self.assertRaises(Locked):privacy.unprotect(scope)
                privacy.unlock(scope,encoded);privacy.unprotect(scope)
                self.assertFalse(vault.protected(scope));self.assertNotIn('_private_locked',chat.store.one(chat.current))
                self.assertTrue((chat.directory/(chat.current+'.meta')).read_bytes().startswith(b'{'))
            finally:viewer.reset(token)

    def test_cross_scope_claim_cannot_encrypt_another_chats_image(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);vault,chat,privacy=self.fixture(root);scope='chat:'+chat.current
            foreign=root/'outputs/MOSS/foreign.png';foreign.parent.mkdir(parents=True);Image.new('RGB',(2,2)).save(foreign)
            with patch('app.paths.OUTPUTS',root/'outputs'):
                GalleryGroups(root/'data/opengym.sqlite3').assign_chat('chat:'+'f'*32,'Other','MOSS/foreign.png')
            chat.conversations[chat.current]['messages']=[{'role':'user','content':'fixture','requests':[{'asset':'MOSS/foreign.png'}]}]
            _,config,encoded=credentials(scope,self.rsa);token=viewer.set('one')
            try:privacy.protect(scope,config,encoded,{'name':'Protected fixture'});self.assertTrue(foreign.read_bytes().startswith(b'\x89PNG'))
            finally:viewer.reset(token)

    def test_http_returns_ciphertext_and_other_browser_or_reload_cannot_read(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from app import api
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);vault,chat,privacy=self.fixture(root);identity=chat.current;scope='chat:'+identity
            studio=privacy.studio;chat.conversations[identity]['messages']=[{'role':'user','content':'SYNTHETIC_HTTP_PRIVATE'}];chat._save(identity)
            path=root/'outputs/MOSS/http-fixture.png';path.parent.mkdir(parents=True);Image.new('RGB',(2,2),'red').save(path)
            path.with_suffix('.meta').write_text('{}')
            chat.conversations[identity]['messages'][0]['requests']=[{'asset':'MOSS/http-fixture.png'}]
            key,config,encoded=credentials(scope,self.rsa)
            with patch.object(api,'ROOT',root/'inference/MOSS'),patch.object(api,'OUTPUTS',root/'outputs'),patch('app.paths.OUTPUTS',root/'outputs'),patch('app.resources.ResourceMonitor',return_value=SimpleNamespace(snapshot=lambda:{})):
                application=FastAPI();application.include_router(api.router(studio))
                with TestClient(application) as first,TestClient(application) as second:
                    reset=first.post('/opengym/privacy/session/reset',json={})
                    self.assertEqual(reset.status_code,200);self.assertIn('HttpOnly',reset.headers['set-cookie']);self.assertIn('SameSite=strict',reset.headers['set-cookie'])
                    protected=first.post('/opengym/privacy/protect',json={'scope':scope,'config':config,'key':encoded,'presentation':{'name':'Protected fixture'}})
                    self.assertEqual(protected.status_code,200,protected.text)
                    response=first.get('/opengym/media/MOSS/http-fixture.png')
                    self.assertEqual(response.status_code,200);self.assertEqual(response.headers['x-opengym-encrypted'],'1')
                    self.assertEqual(response.headers['cache-control'],'no-store');self.assertTrue(response.content.startswith(MAGIC))
                    self.assertTrue(open_envelope(response.content,scope,key).startswith(b'\x89PNG'))
                    self.assertEqual(second.get('/opengym/media/MOSS/http-fixture.png').status_code,423)
                    self.assertTrue(vault.protected(scope))  # PIN-free deletion is covered by a separate fixture.
                    second.get('/opengym/privacy')
                    self.assertEqual(second.post('/opengym/privacy/unlock',json={'scope':scope,'key':encoded}).status_code,200)
                    first.post('/opengym/privacy/session/reset',json={})
                    self.assertEqual(first.get('/opengym/media/MOSS/http-fixture.png').status_code,423)
                    self.assertEqual(second.get('/opengym/media/MOSS/http-fixture.png').status_code,200)
                    self.assertEqual(second.post('/opengym/privacy/lock',json={'scope':scope}).status_code,200)
                    self.assertEqual(second.get('/opengym/media/MOSS/http-fixture.png').status_code,423)

    def test_roleplay_memory_and_transcript_are_encrypted_and_deleted_together(self):
        spec=importlib.util.spec_from_file_location('private_roleplay_fixture',Path(__file__).parents[1]/'plugins/src/roleplay/backend.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);vault,chat,privacy=self.fixture(root)
            data=root/'data/plugin-data/roleplay';data.mkdir(parents=True)
            outputs=root/'outputs/plugins/roleplay';outputs.mkdir(parents=True)
            models=SimpleNamespace(snapshot=lambda:{'defaults':{'chat':'fixture','orchestration':'fixture','text_to_image':'fixture'},'providers':[]},
                engine=lambda *args:chat.engine,spec=lambda *args:{'id':'fixture'})
            context=SimpleNamespace(root=root,data=data,outputs=outputs,privacy=privacy,jobs=chat.jobs,models=models,
                tasks=SimpleNamespace(group_images=lambda *args:None),enabled=lambda:True)
            roleplay=module.Roleplay(context,start=False)
            privacy.studio.plugins=SimpleNamespace(active=lambda name:{'service':roleplay},loaded={'roleplay':{'service':roleplay}})
            identity=roleplay.new({'title':'SYNTHETIC_ROLEPLAY','scenario':'An empty synthetic test room.','images':False})['id'];scope='roleplay:'+identity
            roleplay.chats[identity]['messages']=[{'role':'user','content':'SYNTHETIC_ROLEPLAY','status':'complete'}]
            portrait=root/'outputs/MOSS/roleplay-reference.png';portrait.parent.mkdir(parents=True,exist_ok=True)
            Image.new('RGB',(2,2),'green').save(portrait)
            portrait.with_suffix('.meta').write_text('{"prompt":"SYNTHETIC_ROLEPLAY"}')
            reference={'id':'c'*32,'type':'image','asset':'MOSS/roleplay-reference.png','status':'complete'}
            exported=outputs/(reference['id']+'.png');exported.write_bytes(portrait.read_bytes())
            exported.with_suffix('.meta').write_text(json.dumps({'source':reference['asset']}))
            roleplay.chats[identity]['setup_assets']=[reference]
            roleplay.chats[identity]['profile']['characters']=[{'id':'d'*32,'name':'Synthetic figure','description':'SYNTHETIC_ROLEPLAY','reference':reference}]
            roleplay.memories[identity]['summary']='SYNTHETIC_ROLEPLAY';roleplay.save(identity)
            _,config,encoded=credentials(scope,self.rsa);token=viewer.set('one')
            try:
                privacy.protect(scope,config,encoded,{'name':'Protected fixture'})
                self.assertTrue(roleplay.path(identity).read_bytes().startswith(MAGIC));self.assertNotIn(b'SYNTHETIC_ROLEPLAY',roleplay.store.path.read_bytes())
                for file in (portrait,portrait.with_suffix('.meta'),exported,exported.with_suffix('.meta')):
                    self.assertTrue(file.read_bytes().startswith(MAGIC))
                privacy.lock(scope);self.assertTrue(roleplay.state({'id':identity})['locked'])
                self.assertTrue(vault.protected(scope))  # PIN-free deletion is tested separately.
                privacy.unlock(scope,encoded);self.assertEqual(roleplay.memories[identity]['summary'],'SYNTHETIC_ROLEPLAY')
                privacy.lock(scope);roleplay.call('delete',{'id':identity});self.assertFalse(roleplay.path(identity).exists());self.assertFalse(vault.protected(scope))
                self.assertFalse(portrait.exists());self.assertFalse(exported.exists())
            finally:viewer.reset(token)

    def test_interrupted_migration_is_reported_and_resumes_after_unlock(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);vault,chat,privacy=self.fixture(root);scope='chat:'+chat.current
            original=root/'outputs/MOSS/resume.png';original.parent.mkdir(parents=True);Image.new('RGB',(2,2)).save(original)
            original.with_suffix('.meta').write_text('{}')
            chat.conversations[chat.current]['messages']=[{'role':'user','content':'fixture','requests':[{'asset':'MOSS/resume.png'}]}]
            _,config,encoded=credentials(scope,self.rsa);token=viewer.set('one')
            try:
                with patch.object(vault,'encrypt_file',side_effect=OSError('synthetic interrupted write')):
                    with self.assertRaises(OSError):privacy.protect(scope,config,encoded,{'name':'Protected fixture'})
                self.assertTrue(vault.public(scope)['pending'])
                privacy.lock(scope);privacy.unlock(scope,encoded)
                self.assertFalse(vault.public(scope)['pending']);self.assertTrue(original.read_bytes().startswith(MAGIC))
            finally:viewer.reset(token)

    def test_second_device_unlock_keeps_running_message_and_image_references(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);vault,chat,privacy=self.fixture(root);identity=chat.current;scope='chat:'+identity
            _,config,encoded=credentials(scope,self.rsa);first=viewer.set('one')
            try:
                privacy.protect(scope,config,encoded,{'name':'Protected fixture'})
                conversation=chat.conversations[identity]
                request={'id':'a'*32,'status':'running'}
                answer={'role':'assistant','content':'fixture','requests':[request]}
                conversation['messages'].append(answer);chat._save(identity)
                second=viewer.set('two')
                try:
                    privacy.unlock(scope,encoded)
                    self.assertIs(chat.conversations[identity],conversation)
                    self.assertIs(chat.conversations[identity]['messages'][-1]['requests'][0],request)
                    request.update(status='complete',url='/api/media/Qwen/fixture.png');chat._save(identity)
                    self.assertEqual(chat.snapshot(identity)['messages'][-1]['requests'][0]['status'],'complete')
                finally:viewer.reset(second)
            finally:viewer.reset(first)
