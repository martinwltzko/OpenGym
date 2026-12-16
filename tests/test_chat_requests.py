import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from app.chat import ChatService
from app.chat_requests import ConversationRequests
from app.jobs import StudioJobs
from app.model_tasks import ModelTasks, image_request


class ChatRequests(unittest.TestCase):
    def test_instruct_model_without_json_grammar_uses_prompt_and_validates_answer(self):
        calls=[]
        class Engine:
            supports_json_schema=False
            def installed(self):return True
            def unload(self):calls.append('unloaded')
            def generate(self,messages,limit,temperature,context,update,**options):
                self_test.assertEqual(options,{})
                update('<think>Plan the scene.</think>\n{"requests":[{"type":"image","prompt":"A blue cup on a table"}]}',{'status':'complete'})
        self_test=self;engine=Engine()
        tasks=ModelTasks(SimpleNamespace(models=SimpleNamespace(engine=lambda *args:engine),prepare=lambda engine:None))
        requests=tasks.plan_image('any-chat-model','Draw a blue cup.','Here is the cup.',SimpleNamespace(check=lambda:None))
        self.assertEqual(requests,[{'type':'image','prompt':'A blue cup on a table'}])
        self.assertEqual(calls,['unloaded'])
        with self.assertRaises(ValueError):image_request('<think>Hidden</think>{"requests":[{"type":"shell","prompt":"run"}]}')

    def test_per_chat_settings_queued_images_and_temporary_privacy(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);jobs=StudioJobs(root/'job.json')
            engine=SimpleNamespace(installed=lambda:True,unload=lambda:None)
            service=ChatService(jobs,lambda:None,root,engine)
            models=SimpleNamespace(snapshot=lambda:{'defaults':{'orchestration':'helper','text_to_image':'picture'}},
                spec=lambda role,identity:{'id':identity},engine=lambda role,identity:engine)
            tools=ConversationRequests(service,models,lambda engine:None);service.requests=tools
            first=service.current;second=service.new()['current']
            tools.configure(first,{'enabled':True,'instruct_model':'helper-2','image_model':'picture-2'})
            self.assertFalse(service.snapshot(second)['requests_profile']['enabled'])
            self.assertEqual(service.store.load()[first]['requests_profile']['instruct_model'],'helper-2')
            calls=[]
            tools.tasks=SimpleNamespace(plan_image=lambda model,user,reply,job:(calls.append(model) or [{'type':'image','prompt':'A red key'}]),
                image=lambda model,prompt,job,token,**kwargs:{'url':'/api/media/Qwen/'+token+'.png'})
            answer={'role':'assistant','content':'Here is the key.'}
            service.conversations[first]['messages'].append(answer)
            job=SimpleNamespace(check=lambda:None)
            tools.after_reply(first,'Draw a key.',answer,job)
            deadline=time.monotonic()+3
            while jobs.snapshot()['active'] and time.monotonic()<deadline:jobs.thread.join(.1)
            self.assertEqual(calls,['helper-2'])
            self.assertEqual(service.snapshot(first)['messages'][0]['requests'][0]['status'],'complete')
            temporary=service.new(True)['current']
            tools.configure(temporary,{'enabled':True,'instruct_model':'helper','image_model':'picture'})
            tools.after_reply(temporary,'Draw a key.',answer,job)
            self.assertEqual(calls,['helper-2','helper'])
            deadline=time.monotonic()+3
            while jobs.snapshot()['active'] and time.monotonic()<deadline:jobs.thread.join(.1)
            self.assertNotIn(temporary,service.store.load())

    def test_enabled_chat_tells_the_text_model_that_local_image_generation_exists(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);jobs=StudioJobs(root/'job.json');histories=[]
            engine=SimpleNamespace(installed=lambda:True,unload=lambda:None,
                generate=lambda history,limit,temp,job,update:(histories.append(history),update('I will create it.',{'status':'complete'})))
            service=ChatService(jobs,lambda:None,root,engine)
            models=SimpleNamespace(snapshot=lambda:{'defaults':{'orchestration':'helper','text_to_image':'picture'}},
                spec=lambda role,identity:{'id':identity},engine=lambda role,identity:engine)
            tools=ConversationRequests(service,models,lambda engine:None);service.requests=tools
            tools.tasks=SimpleNamespace(plan_image=lambda *args:[])
            tools.configure(service.current,{'enabled':True,'instruct_model':'helper','image_model':'picture'})
            service.send('Create a picture of a garden.',service.current);jobs.thread.join(3)
            self.assertIn('CAN generate images locally',histories[0][0]['content'])
            self.assertIn('Do not say you cannot create',histories[0][0]['content'])

    def test_deleting_a_chat_cancels_its_queued_picture(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);jobs=StudioJobs(root/'job.json');gate=threading.Event()
            service=ChatService(jobs,lambda:None,root,SimpleNamespace(installed=lambda:True))
            identity=service.current
            models=SimpleNamespace(snapshot=lambda:{'defaults':{'orchestration':'helper','text_to_image':'picture'}})
            tools=ConversationRequests(service,models,lambda engine:None)
            tools.tasks=SimpleNamespace(image=lambda *args:self.fail('Deleted chat must not generate'))
            answer={'role':'assistant','content':'A key'};service.conversations[identity]['messages'].append(answer)
            jobs.start('test','busy',0,lambda job:gate.wait(2),lambda:None)
            tools.enqueue(identity,answer,{'image_model':'picture'},{'type':'image','prompt':'A key'})
            self.assertEqual(len(jobs.snapshot()['queue']),1)
            service.delete(identity)
            self.assertEqual(jobs.snapshot()['queue'],[])
            gate.set();jobs.thread.join(3)


if __name__=='__main__':unittest.main()
