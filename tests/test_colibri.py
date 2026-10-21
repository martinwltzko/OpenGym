import json
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.jobs import JobCancelled,StudioJobs
from app.models.colibri import ColibriEngine
from app.models.colibri_service import ColibriTests


class Context:
    def __init__(self):self.cancelled=threading.Event()
    def check(self):
        if self.cancelled.is_set():raise JobCancelled()
    def report(self,*args,**kwargs):pass


class ColibriChecks(unittest.TestCase):
    def test_partial_checkpoint_is_never_installed_and_full_sizes_are_required(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);weights=root/'weights';weights.mkdir();package=root/'inference';package.mkdir()
            files=[{'path':'config.json','size':29},{'path':'model.safetensors','size':8}]
            (package/'deepseek-manifest.json').write_text(json.dumps({'files':files}),encoding='utf-8')
            runtime=package/'runtime';runtime.mkdir()
            for name in ('coli','deepseek_v4.exe'):(runtime/name).write_bytes(b'runtime')
            (package/'runtime-ready.json').write_text('{}',encoding='utf-8')
            config=json.dumps({'model_type':'deepseek_v4'},separators=(',',':'))
            files[0]['size']=len(config.encode());(package/'deepseek-manifest.json').write_text(json.dumps({'files':files}),encoding='utf-8')
            (weights/'config.json').write_text(config,encoding='utf-8');(weights/'model.safetensors.part').write_bytes(b'1234')
            with patch('app.models.colibri.PACKAGE',package):
                engine=ColibriEngine(weights,backend='cpu')
                state=engine.status(True)
                self.assertFalse(state['installed']);self.assertEqual(state['received_bytes'],files[0]['size']+4)
                (weights/'model.safetensors').write_bytes(b'12345678')
                self.assertTrue(engine.status(True)['installed'])
                (weights/'model.safetensors').write_bytes(b'truncated')
                self.assertFalse(engine.status(True)['installed'])

    def test_only_internal_loopback_command_and_sanitized_local_environment(self):
        engine=ColibriEngine('models/DeepSeek-V4-Flash-0731',backend='cpu')
        command=engine.command(12345)
        self.assertEqual(command[command.index('--host')+1],'127.0.0.1')
        self.assertEqual(command[command.index('--gpu')+1],'none')
        with patch.dict('os.environ',{'COLI_MODEL_MIRROR':'Z:/untrusted','CLUSTER_WORKERS':'remote:9','V4_PREFIX_CKPT_DISK':'1'}):
            env=engine.environment()
        self.assertNotIn('CLUSTER_WORKERS',env);self.assertNotIn('COLI_MODEL_MIRROR',env)
        self.assertEqual(env['V4_PREFIX_CKPT_DISK'],'0');self.assertEqual(env['COLI_V4_SAVE_USAGE'],'0')
        self.assertEqual(env['COLI_VULKAN'],'0');self.assertEqual(env['COLI_API_KEY'],engine.api_key)
        self.assertFalse(engine.http.trust_env)
        for path in ('https://example.org/model','//server/model','\\\\server\\model'):
            with self.assertRaises(ValueError):ColibriEngine(path)
        with self.assertRaises(ValueError):ColibriEngine('models/Test',ram_gb=999)

    def serve(self,engine,decision=False,cancel=False):
        test=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                test.assertEqual(self.headers.get('Authorization'),'Bearer '+engine.api_key)
                data=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                test.assertEqual(data['model'],engine.model_name)
                self.send_response(200);self.send_header('Content-Type','application/json' if decision else 'text/event-stream');self.end_headers()
                if decision:
                    test.assertEqual(self.path,'/v1/systemone')
                    self.wfile.write(json.dumps({'answers':{'department':{'choice':'billing','confidence':.98}},'usage':{'output_tokens':0}}).encode());return
                test.assertEqual(self.path,'/v1/chat/completions')
                for value in ('OpenGym ','ready'):
                    self.wfile.write(('data: '+json.dumps({'choices':[{'delta':{'content':value}}]})+'\n\n').encode());self.wfile.flush()
                if cancel:test.context.cancelled.set();time.sleep(.3);return
                self.wfile.write(b'data: {"usage":{"completion_tokens":2},"choices":[]}\n\ndata: [DONE]\n\n')
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        engine.url='http://127.0.0.1:'+str(server.server_address[1]);self.addCleanup(server.server_close);self.addCleanup(server.shutdown)

    def test_streams_local_chat_and_keeps_usage(self):
        engine=ColibriEngine('models/Test',backend='cpu');self.context=Context();self.serve(engine)
        updates=[]
        with patch.object(engine,'ensure'):
            metrics=engine.generate([{'role':'user','content':'hi'}],32,0,self.context,lambda text,state:updates.append((text,state)))
        self.assertEqual(updates[-1][0],'OpenGym ready');self.assertEqual(metrics['tokens'],2)
        self.assertEqual(updates[-1][1]['status'],'complete')
        with self.assertRaises(ValueError):engine.generate([],32,0,self.context,lambda *a:None,response_format={'type':'json_schema'})

    def test_decisions_are_separate_from_chat_and_cancellation_releases_worker(self):
        engine=ColibriEngine('models/Laya',family='laya');self.context=Context();self.serve(engine,decision=True)
        with patch.object(engine,'ensure'):
            result=engine.decide('billed twice',{'department':{'type':'choice'}},self.context)
        self.assertEqual(result['answers']['department']['choice'],'billing')
        with self.assertRaises(ValueError):engine.generate([],32,0,self.context,lambda *a:None)
        chat=ColibriEngine('models/Test',backend='cpu');self.context=Context();self.serve(chat,cancel=True)
        with patch.object(chat,'ensure'),patch.object(chat,'unload') as unload:
            with self.assertRaises(JobCancelled):chat.generate([],32,0,self.context,lambda *a:None)
            unload.assert_called_once()

    def test_queued_native_test_can_be_cancelled_without_touching_current_job(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);jobs=StudioJobs(root/'jobs.json');gate=threading.Event()
            engine=SimpleNamespace(installed=lambda:True,unload=lambda:None,family='laya')
            studio=SimpleNamespace(jobs=jobs,models=SimpleNamespace(spec=lambda **kw:{'adapter':'app.models.adapters:colibri','label':'Laya'},engine=lambda **kw:engine))
            tests=ColibriTests(studio,root/'tests.json')
            jobs.start('image','Other',0,lambda job:gate.wait(2),lambda:None)
            try:
                tests.submit('laya');self.assertEqual(len(jobs.snapshot()['queue']),1)
                jobs.cancel(tests.snapshot()['laya']['job_id'])
                self.assertEqual(tests.snapshot()['laya']['status'],'cancelled');self.assertFalse(jobs.cancelled.is_set())
            finally:gate.set();jobs.thread.join(3)

    def test_native_test_records_result_and_unloads_model(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);jobs=StudioJobs(root/'jobs.json');released=[]
            engine=SimpleNamespace(installed=lambda:True,unload=lambda:released.append(True),family='laya',
                decide=lambda *args:{'answers':{'department':{'choice':'billing','confidence':.99}}})
            studio=SimpleNamespace(jobs=jobs,prepare_engine=lambda engine:None,models=SimpleNamespace(
                spec=lambda **kw:{'adapter':'app.models.adapters:colibri','label':'Laya'},engine=lambda **kw:engine))
            tests=ColibriTests(studio,root/'tests.json');tests.submit('laya');jobs.thread.join(3)
            result=tests.snapshot()['laya'];self.assertEqual(result['status'],'completed');self.assertTrue(result['passed'])
            self.assertTrue(released);self.assertEqual(ColibriTests(studio,root/'tests.json').snapshot()['laya']['status'],'completed')
