"""The protected TTS protocol never spills its request or stdout to disk."""
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.privacy import get_vault
from test_privacy import credentials

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('fixture_voice_engine',ROOT/'inference/TTS/engine.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class Input(io.StringIO):
    def close(self):self.saved=self.getvalue();super().close()

class VoiceEngineProtocol(unittest.TestCase):
    def test_private_request_uses_stdin_and_redacts_all_worker_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);runtime=root/'inference/TTS';runtime.mkdir(parents=True);scope='chat:'+'a'*32
            _key,config,_encoded=credentials(scope);get_vault(root).create(scope,config)
            stream=Input();result={'path':str(root/'outputs/TTS/test.wav'),'clips':[{'metadata':{'text':'VOICE_FIXTURE_SECRET'}}]}
            fake=SimpleNamespace(stdin=stream,stdout=io.StringIO('worker diagnostic VOICE_FIXTURE_SECRET\nOPENGYM_EVENT '+json.dumps({'progress':.5,'description':'Erzeuge Sprachausgabe …'})+'\nOPENGYM_RESULT '+json.dumps(result)+'\n'),wait=lambda **kw:0,poll=lambda:0)
            calls=[]
            with patch.object(module,'ROOT',runtime),patch.object(module.subprocess,'Popen',side_effect=lambda *a,**kw:(calls.append((a,kw)) or fake)),patch('llm_engine.ProcessJob',return_value=SimpleNamespace(close=lambda:None)):
                engine=module.VoiceEngine();engine.installed=lambda:True
                actual=engine.generate({'text':'VOICE_FIXTURE_SECRET','owner':{'scope':scope,'token':'b'*32}},SimpleNamespace(check=lambda:None,report=lambda *a,**kw:None))
            self.assertEqual(actual,result);self.assertEqual(calls[0][0][0][-1],'-');self.assertIn('VOICE_FIXTURE_SECRET',stream.saved)
            self.assertFalse(list((runtime/'cache/requests').glob('*')))
            self.assertNotIn('VOICE_FIXTURE_SECRET',(runtime/'logs/worker.log').read_text())

if __name__=='__main__':unittest.main()
