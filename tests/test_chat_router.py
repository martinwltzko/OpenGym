import copy
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

from app.chat import ChatService
from app.chat_requests import ConversationRequests
from app.chat_router import ChatRouter
from app.jobs import StudioJobs

class Engine:
    def __init__(self,name):self.model_name=name;self.histories=[];self.releases=0;self.answer={}
    def installed(self):return True
    def unload(self):self.releases+=1
    def decide(self,state,questions,job):self.questions=questions;self.state=state;return self.answer
    def generate(self,history,limit,temperature,job,update):self.histories.append(history);update('Eine kurze Testantwort.',{'status':'complete'})

class Models:
    def __init__(self):
        self.rows=[{'id':'fast','label':'Fast','installed':True,'resident':True,'capabilities':['chat']},
            {'id':'quality','label':'Quality','installed':True,'capabilities':['chat']},
            {'id':'missing','label':'Missing','installed':False,'capabilities':['chat']},
            {'id':'image','label':'Picture','installed':True,'capabilities':['text_to_image']},
            {'id':'qwen-image','label':'Edit','installed':True,'capabilities':['image_edit']},
            {'id':'tts','label':'Qwen TTS','installed':True,'capabilities':['speech']},
            {'id':'laya-colibri','label':'Laya','installed':True,'capabilities':['decision']}]
        self.engines={r['id']:Engine(r['id']) for r in self.rows}
    def snapshot(self):return {'providers':copy.deepcopy(self.rows),'defaults':{'chat':'quality','orchestration':'fast','text_to_image':'image','speech':'tts'}}
    def spec(self,role=None,identity=None):
        identity=identity or self.snapshot()['defaults'][role]
        row=next(r for r in self.rows if r['id']==identity)
        if role not in row['capabilities']:raise ValueError('Wrong capability')
        return dict(row,adapter='app.models.adapters:qwen_tts' if role=='speech' else 'fixture')
    def engine(self,role=None,identity=None):return self.engines[identity or self.snapshot()['defaults'][role]]

class ChatRouting(unittest.TestCase):
    def setUp(self):
        self.models=Models();self.router=ChatRouter(self.models,lambda engine:None)
        self.profile={'router_enabled':True,'router_model':'laya-colibri','enabled':True,'images':True,'voice_enabled':True,'image_model':'image','voice_model':'tts'}
        self.job=SimpleNamespace(check=lambda:None,report=lambda *a,**k:None,cancelled=threading.Event())
    def test_disabled_does_not_run_decision_model(self):
        self.models.engines['laya-colibri'].decide=lambda *a:self.fail('Disabled router ran')
        result=self.router.select('Hallo.',{'router_enabled':False},'quality',self.job)
        self.assertEqual(result['chat_model'],'quality')
    def test_selects_only_installed_models_and_releases_laya(self):
        engine=self.models.engines['laya-colibri'];engine.answer={'answers':{'chat_model':{'choice':'fast','confidence':.92}}}
        result=self.router.select('Antworte ganz kurz: Hallo. ',self.profile,'quality',self.job)
        self.assertEqual(result['chat_model'],'fast');self.assertEqual(engine.releases,1)
        self.assertEqual(set(engine.questions['chat_model']['criteria']),{'fast','quality'})
        self.assertNotIn('image_model',result['choices']);self.assertNotIn('voice_model',result['choices'])
    def test_invalid_or_uncertain_choice_falls_back_without_extra_tools(self):
        for choice,score in [('missing',1),('shell',1),('fast',.1),('fast',float('nan'))]:
            self.models.engines['laya-colibri'].answer={'answers':{'chat_model':{'choice':choice,'confidence':score}}}
            result=self.router.select('Hallo.',self.profile,'quality',self.job)
            self.assertEqual(result['chat_model'],'quality');self.assertTrue(result['fallback'])
    def test_explicit_named_model_wins_and_media_gates_remain_authoritative(self):
        result=self.router.select('Bitte Quality verwenden und eine Sprachnachricht senden.',self.profile,'fast',self.job)
        self.assertEqual(result['chat_model'],'quality');self.assertEqual(result['profile']['voice_model'],'tts')
        self.assertNotIn('image_model',result['choices'])
        result=self.router.select('Sende eine Sprachnachricht und erstelle ein Bild.',dict(self.profile,enabled=False,voice_enabled=False),'quality',self.job)
        self.assertNotIn('image_model',result['choices']);self.assertNotIn('voice_model',result['choices'])
    def test_native_entropy_confidence_uses_validated_probability_margin(self):
        self.models.engines['laya-colibri'].answer={'answers':{'chat_model':{'choice':'fast','confidence':.09,'probabilities':{'fast':.72,'quality':.28}}}}
        self.assertEqual(self.router.select('Hallo.',self.profile,'quality',self.job)['chat_model'],'fast')
        self.models.engines['laya-colibri'].answer['answers']['chat_model']['probabilities']={'fast':.52,'quality':.48}
        self.assertEqual(self.router.select('Hallo.',self.profile,'quality',self.job)['chat_model'],'quality')

    def test_router_failure_preserves_current_selection(self):
        def fail(*a):raise RuntimeError('fixture offline')
        self.models.engines['laya-colibri'].decide=fail
        result=self.router.select('Hallo.',self.profile,'quality',self.job)
        self.assertTrue(result['fallback']);self.assertEqual(result['chat_model'],'quality')
    def test_real_chat_service_uses_routed_engine_and_preserves_global_defaults(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);jobs=StudioJobs(root/'job.json');models=self.models
            chat=ChatService(jobs,lambda:None,root,engine=models.engines['quality'],engine_factory=lambda identity:models.engine('chat',identity),prepare_engine=lambda engine:None)
            requests=ConversationRequests(chat,models,lambda engine:None);chat.requests=requests
            requests.configure(chat.current,{'enabled':False,'instruct_model':'fast','image_model':'image','router_enabled':True,'router_model':'laya-colibri'})
            models.engines['laya-colibri'].answer={'answers':{'chat_model':{'choice':'fast','confidence':.9}}}
            chat.send('Eine kurze Begrüßung, bitte.',chat.current,model='quality');jobs.thread.join(5)
            self.assertEqual(len(models.engines['fast'].histories),1);self.assertEqual(models.engines['quality'].histories,[])
            answer=chat.snapshot()['messages'][-1];self.assertEqual(answer['routing']['chat_model']['id'],'fast')
            self.assertEqual(models.snapshot()['defaults']['chat'],'quality');self.assertTrue(models.engines['laya-colibri'].releases)

    def test_roleplay_uses_the_same_optional_router(self):
        from test_roleplay import Roleplays
        fixture=Roleplays()
        with tempfile.TemporaryDirectory() as temp:
            service=fixture.setup_service(Path(temp));identity=fixture.identity
            fixture.context.models=self.models
            self.models.engines['laya-colibri'].answer={'answers':{'chat_model':{'choice':'fast','confidence':.9}}}
            service.update({'id':identity,'scenario':'A neutral room.','model':'quality','instruct_model':'fast','memory_model':'fast','images':False,'router_enabled':True,'router_model':'laya-colibri'})
            service.send({'id':identity,'message':'Eine kurze Begrüßung, bitte.'});fixture.finish_jobs()
            self.assertEqual(len(self.models.engines['fast'].histories),1)
            self.assertEqual(self.models.engines['quality'].histories,[])
            self.assertEqual(service.chats[identity]['messages'][-1]['routing']['chat_model']['id'],'fast')

if __name__=='__main__':unittest.main()
