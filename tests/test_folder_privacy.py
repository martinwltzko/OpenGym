"""All folders, conversations and media in this file are disposable synthetic fixtures."""
import json
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image

from app.gallery_groups import GalleryGroups
from app.jobs import StudioJobs
from app.privacy import get_vault
from app.privacy.crypto import MAGIC
from app.privacy.service import PrivacyService
from app.privacy.vault import Locked, viewer
from app.spaces import snapshot
from app.thumbnails import ThumbnailStore
from test_privacy import credentials


class PrivateFolders(unittest.TestCase):
    def fixture(self, root, audio=False):
        vault=get_vault(root)
        studio=SimpleNamespace(jobs=StudioJobs(root/'data/jobs.json'),plugins=SimpleNamespace(loaded={}))
        privacy=PrivacyService(studio,vault)
        groups=privacy.folders.groups;assets=[]
        for index in range(2):
            path=root/('outputs/TTS' if audio else 'outputs/Qwen-Image')/f'fixture-{index}.{"wav" if audio else "png"}'
            path.parent.mkdir(parents=True,exist_ok=True)
            if audio:
                with wave.open(str(path),'wb') as stream:
                    stream.setparams((1,2,24000,0,'NONE','not compressed'));stream.writeframes(b'\x01\0'*240)
                meta={'text':'ONLY_FIXTURE_SPEECH','duration':.01,'speaker':'Fixture','schema':'opengym.voice.v1'}
            else:
                Image.new('RGB',(3,3),'blue').save(path)
                meta={'parameters':{'prompt':'ONLY_FIXTURE_PROMPT'}}
            path.with_suffix('.meta').write_text(json.dumps(meta),encoding='utf-8')
            assets.append(path)
        ids=[path.relative_to(root/'outputs').as_posix() for path in assets]
        identity=groups.combine(ids[0],ids[1])['id'];groups.rename(identity,'ONLY_FIXTURE_FOLDER_TITLE')
        return vault,privacy,groups,identity,assets

    def test_images_metadata_thumbnails_exports_and_folder_name_are_encrypted(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            with patch('app.paths.OUTPUTS',root/'outputs'):
                vault,privacy,groups,identity,images=self.fixture(root)
                token='b'*32;folder=root/'outputs/plugins/image-batch';folder.mkdir(parents=True)
                export=folder/(token+'_01.png');export.write_bytes(images[0].read_bytes())
                meta=json.loads(images[0].with_suffix('.meta').read_text())
                meta['plugin_batch']={'plugin':'image-batch','batch':token,'index':0}
                images[0].with_suffix('.meta').write_text(json.dumps(meta));export.with_suffix('.meta').write_text(json.dumps(meta))
                archive=folder/(token+'.zip');archive.write_bytes(b'OLD_CLEAR_ARCHIVE')
                chat_token='c'*32;chat_copy=root/'outputs/Qwen'/(chat_token+'.png')
                chat_copy.parent.mkdir();chat_copy.write_bytes(images[1].read_bytes())
                owner={'scope':'chat:'+'d'*32,'token':chat_token}
                images[1].with_suffix('.meta').write_text(json.dumps({'owner':owner}))
                chat_copy.with_suffix('.meta').write_text(json.dumps({'owner':owner}))
                thumbnails=ThumbnailStore(root/'data/opengym.sqlite3',root/'outputs')
                thumb=thumbnails.save('Qwen-Image/fixture-0.png',images[0]);thumb_path=root/'outputs/thumbnails'/Path(thumb['url']).name
                scope='space:'+identity;key,config,encoded=credentials(scope);config['pin_digits']=4
                session=viewer.set('fixture-browser-a')
                try:
                    privacy.protect(scope,config,encoded,{'name':'Protected fixture'})
                    for path in [*images,*(p.with_suffix('.meta') for p in images),export,export.with_suffix('.meta'),thumb_path,chat_copy,chat_copy.with_suffix('.meta')]:
                        self.assertTrue(path.read_bytes().startswith(MAGIC),path)
                        self.assertNotIn(b'ONLY_FIXTURE_PROMPT',path.read_bytes())
                    self.assertFalse(archive.exists())
                    self.assertNotIn(b'ONLY_FIXTURE_FOLDER_TITLE',groups.store.path.read_bytes())
                    self.assertEqual(privacy.folders.detail(identity)['name'],'Protected fixture')
                    other=viewer.set('fixture-browser-b')
                    try:
                        self.assertTrue(privacy.folders.detail(identity)['locked'])
                        self.assertEqual(privacy.folders.detail(identity)['name'],'Protected fixture')
                        with self.assertRaises(Locked):vault.read(images[0])
                        self.assertEqual(privacy.index()['files'],[])
                        privacy.unlock(scope,encoded)
                        self.assertTrue(vault.read(images[0]).startswith(b'\x89PNG'))
                        privacy.folders.rename(identity,'RENAMED_FIXTURE')
                        self.assertNotIn(b'RENAMED_FIXTURE',groups.store.path.read_bytes())
                        privacy.unprotect(scope)
                        self.assertFalse(vault.protected(scope))
                        self.assertEqual(groups.snapshot()[0]['name'],'RENAMED_FIXTURE')
                        self.assertTrue(images[0].read_bytes().startswith(b'\x89PNG'))
                    finally:viewer.reset(other)
                finally:viewer.reset(session)

    def test_interrupted_migration_rebuilds_all_file_registrations(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            with patch('app.paths.OUTPUTS',root/'outputs'):
                vault,privacy,groups,identity,images=self.fixture(root)
                scope='space:'+identity;_,config,encoded=credentials(scope)
                vault.create(scope,config,pending=True);vault.register_file(images[0],scope)
                session=viewer.set('fixture-browser')
                try:
                    privacy.unlock(scope,encoded)
                    self.assertFalse(vault.public(scope)['pending'])
                    for path in images:
                        self.assertTrue(path.read_bytes().startswith(MAGIC))
                        self.assertTrue(path.with_suffix('.meta').read_bytes().startswith(MAGIC))
                    self.assertEqual(privacy.folders.detail(identity)['name'],'ONLY_FIXTURE_FOLDER_TITLE')
                finally:viewer.reset(session)

    def test_audio_folder_is_a_locked_card_and_unlock_restores_its_media(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            with patch('app.paths.OUTPUTS',root/'outputs'),patch('app.spaces.OUTPUTS',root/'outputs'):
                vault,privacy,groups,identity,files=self.fixture(root,audio=True)
                scope='space:'+identity;_,config,encoded=credentials(scope)
                session=viewer.set('fixture-browser')
                try:
                    cover=root/'outputs/MOSS/fixture-cover.png';cover.parent.mkdir()
                    Image.new('RGB',(3,3),'green').save(cover);cover.with_suffix('.meta').write_text('{}')
                    store=ThumbnailStore(root/'data/opengym.sqlite3',root/'outputs')
                    thumbnail=store.save('TTS/fixture-0.wav',cover,cover='MOSS/fixture-cover.png')
                    privacy.protect(scope,config,encoded,{'name':'Protected fixture'});privacy.lock(scope)
                    for path in (cover,cover.with_suffix('.meta'),store.directory/Path(thumbnail['url']).name):
                        self.assertTrue(path.read_bytes().startswith(MAGIC))
                    response=snapshot('speech',None,SimpleNamespace(),groups,str,privacy=privacy.folders)
                    self.assertEqual(len(response['items']),1)
                    card=response['items'][0]
                    self.assertTrue(card['locked']);self.assertEqual(card['previews'],[])
                    self.assertNotIn('ONLY_FIXTURE',json.dumps(response))
                    with self.assertRaises(Locked):snapshot('speech',identity,SimpleNamespace(),groups,str,privacy=privacy.folders)
                    privacy.unlock(scope,encoded)
                    response=snapshot('speech',identity,SimpleNamespace(),groups,str,privacy=privacy.folders)
                    self.assertEqual(len(response['items']),2)
                    self.assertEqual(response['items'][0]['prompt'],'ONLY_FIXTURE_SPEECH')
                    self.assertTrue(vault.read(files[0]).startswith(b'RIFF'))
                    privacy.unprotect(scope)
                    self.assertTrue(files[0].read_bytes().startswith(b'RIFF'))
                finally:viewer.reset(session)

    def test_existing_private_conversation_assets_are_never_rekeyed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            with patch('app.paths.OUTPUTS',root/'outputs'):
                vault,privacy,groups,identity,images=self.fixture(root)
                existing='chat:'+'a'*32;_,old,_=credentials(existing);vault.create(existing,old)
                vault.encrypt_file(images[0],existing);before=images[0].read_bytes()
                scope='space:'+identity;_,config,key=credentials(scope)
                session=viewer.set('fixture-browser')
                try:
                    with self.assertRaises(ValueError):privacy.protect(scope,config,key,{'name':'Protected fixture'})
                    self.assertFalse(vault.protected(scope))
                    self.assertEqual(images[0].read_bytes(),before)
                finally:viewer.reset(session)


if __name__=='__main__':unittest.main()
