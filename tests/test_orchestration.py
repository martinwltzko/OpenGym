"""Titles must not leak temporary chats, resurrect deletes, or block foreground work."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.chat import ChatService
from app.jobs import StudioJobs
from app.models.registry import ModelRegistry
from app.orchestration import TitleOrchestrator, clean_title, title_input


class TitleEngine:
    model_name = 'Test helper'
    model_label = 'Test helper'

    def __init__(self):
        self.calls = []
        self.during = lambda: None

    def installed(self): return True
    def warm(self): pass
    def resident_status(self): return {'loaded':True, 'ram_bytes':1024, 'device':'cpu'}
    def generate_title(self, messages):
        self.calls.append(messages)
        self.during()
        return 'Jahreszeiten einfach erklärt', {'tokens_per_second':26}


class Titles(unittest.TestCase):
    def service(self, root, temporary=False):
        engine = TitleEngine()
        chat = ChatService(StudioJobs(root/'jobs.json'), lambda:None, root, engine)
        identity = chat.new(temporary=temporary)['current']
        with chat.lock:
            conversation = chat.conversations[identity]
            conversation['title'] = 'Erkläre die Jahreszeiten'
            conversation['messages'] = [
                {'role':'user','content':'Erkläre die Jahreszeiten'},
                {'role':'assistant','content':'Die Erdachse ist geneigt.','status':'complete'}]
            chat._save(identity)
        models = SimpleNamespace(engine=lambda role:engine)
        return chat, identity, engine, TitleOrchestrator(models,chat,start=False)

    def test_title_persists_without_reordering_and_runs_outside_job_slot(self):
        with tempfile.TemporaryDirectory() as directory:
            chat, identity, engine, titles = self.service(Path(directory))
            timestamp = chat.conversations[identity]['updated_at']
            gate = threading.Event()
            chat.jobs.start('test','busy',0,lambda context:gate.wait(2),lambda:None)
            try:
                self.assertTrue(titles.generate(identity))
                self.assertTrue(chat.jobs.snapshot()['active'])
                saved = chat.store.load()[identity]
                self.assertEqual(saved['title'],'Jahreszeiten einfach erklärt')
                self.assertEqual(saved['title_stage'],1)
                self.assertEqual(saved['updated_at'],timestamp)
                self.assertIsNone(title_input(saved))
                self.assertEqual(len(engine.calls),1)
            finally:
                gate.set()
                chat.jobs.thread.join(3)

    def test_temporary_title_never_reaches_database_or_exports(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            chat, identity, engine, titles = self.service(root,True)
            titles.generate(identity)
            self.assertEqual(chat.conversations[identity]['title_stage'],1)
            self.assertNotIn(identity,chat.store.load())
            for file in root.rglob('*'):
                if file.is_file():
                    self.assertNotIn('Jahreszeiten einfach erklärt'.encode(),file.read_bytes(),str(file))

    def test_manual_name_and_delete_win_over_inflight_title(self):
        with tempfile.TemporaryDirectory() as directory:
            chat, identity, engine, titles = self.service(Path(directory))
            engine.during = lambda:chat.conversations[identity].update(title='Mein eigener Titel')
            titles.generate(identity)
            self.assertEqual(chat.conversations[identity]['title'],'Mein eigener Titel')
            self.assertIsNone(title_input(chat.conversations[identity]))
            chat.conversations[identity]['title'] = 'Erkläre die Jahreszeiten'
            engine.during = lambda:chat.delete(identity)
            titles.generate(identity)
            self.assertNotIn(identity,chat.conversations)
            self.assertNotIn(identity,chat.store.load())

    def test_third_reply_during_title_is_refined_once(self):
        with tempfile.TemporaryDirectory() as directory:
            chat, identity, engine, titles = self.service(Path(directory))
            finished = threading.Event()
            def during():
                if len(engine.calls) == 1:
                    with chat.lock:
                        for _ in range(2):
                            chat.conversations[identity]['messages'].extend([
                                {'role':'user','content':'Erkläre mehr'},
                                {'role':'assistant','content':'Weitere Erklärung.','status':'complete'}])
                    titles.schedule(identity)  # Coalesced while stage one is pending.
                else:
                    titles.stopped.set()
                    finished.set()
            engine.during = during
            titles.schedule(identity)
            titles.thread.start()
            self.assertTrue(finished.wait(3))
            titles.thread.join(3)
            self.assertEqual(chat.store.load()[identity]['title_stage'],3)
            self.assertEqual(len(engine.calls),2)
            self.assertEqual(titles.pending,set())

    def test_partial_and_cancelled_answers_are_not_named(self):
        conversation = {'title':'Question','messages':[{'role':'user','content':'Question'},
            {'role':'assistant','content':'Partial reply','status':'cancelled'}]}
        self.assertIsNone(title_input(conversation))
        conversation['messages'][-1]['status'] = 'streaming'
        self.assertIsNone(title_input(conversation))
        self.assertEqual(clean_title('<think>ignore</think>\nTitel: „Ein kurzer Titel“'),'Ein kurzer Titel')
        self.assertEqual(clean_title('Beschreibung der Konversation\n"Berghütte bei Sonnenuntergang"'),'Berghütte bei Sonnenuntergang')
        self.assertEqual(clean_title('Gesprächstitel: Jahreszeiten Erklärung\n\nOder kürzer: Jahreszeiten Ursache'),'Jahreszeiten Erklärung')
        self.assertEqual(clean_title('Konversation: Fehlerbehebung CSV in Python'),'Fehlerbehebung CSV in Python')
        self.assertIsNone(clean_title('Sorry, I cannot do that.'))


class Residency(unittest.TestCase):
    def test_helper_is_rejected_before_coding_can_create_a_run(self):
        from app.coding import CodingService
        service = CodingService.__new__(CodingService)
        service.chat = SimpleNamespace(resolve_engine=lambda model:SimpleNamespace(supports_coding=False))
        with self.assertRaisesRegex(ValueError,'Coding-Modell'):
            service.send('no-project','This must never start an agent',model='lfm-fast')

    def test_model_switch_keeps_helper_and_explicit_release_unloads_it(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'models.json'
            path.write_text(json.dumps({'defaults':{'chat':'main','orchestration':'helper'},'providers':{
                'main':{'label':'Main','adapter':'app.models.adapters:llama_cpp','capabilities':['chat']},
                'helper':{'label':'Helper','adapter':'app.models.adapters:resident_text','capabilities':['chat','orchestration']}}}))
            registry = ModelRegistry(path)
            events = []
            registry.engines = {
                'main':SimpleNamespace(unload=lambda:events.append('main'),installed=lambda:True),
                'helper':SimpleNamespace(unload=lambda:events.append('all-helper'),
                    release_transient=lambda:events.append('gpu-helper'),installed=lambda:True)}
            registry.unload()
            self.assertEqual(events,['main','gpu-helper'])
            registry.unload(force=True)
            self.assertEqual(events[-2:],['main','all-helper'])
            registry.reload()
            self.assertEqual(events[-2:],['main','all-helper'])

    def test_existing_defaults_survive_helper_migration(self):
        project = Path(__file__).resolve().parents[1]
        config = json.loads((project/'config/models.default.json').read_text(encoding='utf-8'))
        existing = json.loads(json.dumps(config))
        existing['defaults'].pop('orchestration')
        existing['providers'].pop('lfm-fast')
        existing['defaults']['music'] = 'stable-small-music'
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'data').mkdir(); (root/'config').mkdir()
            (root/'data/models.json').write_text(json.dumps(existing))
            (root/'config/models.default.json').write_text(json.dumps(config))
            (root/'config/models.optional.json').write_text('{"providers":{}}')
            with patch('app.models.registry.ROOT',root):
                registry = ModelRegistry()
            self.assertEqual(registry.config['defaults']['orchestration'],'lfm-fast')
            for role, identity in existing['defaults'].items():
                self.assertEqual(registry.config['defaults'][role],identity)


if __name__ == '__main__':
    unittest.main()
