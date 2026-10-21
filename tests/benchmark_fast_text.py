"""Opt-in native benchmark. No agent tools, chat records, or project writes."""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'inference/LLM'))
from llm_engine import LlmEngine
import psutil

class Context:
    def check(self): pass
    def report(self, *args, **kwargs): pass

def run():
    records = []
    for device, layers, port in [('cpu',0,8191),('gpu',99,8192)]:
        engine = LlmEngine('inference/LLM/fast-text-manifest.json', {
            'context_size':4096,'gpu_layers':layers,'port':port,'threads':4,
            'batch_size':256,'micro_batch_size':128,'background':device=='cpu',
            'sampling':{'top_k':50,'top_p':1.0,'repeat_penalty':1.05,'presence_penalty':0.0}})
        try:
            start = time.monotonic(); engine.ensure(Context()); load = time.monotonic()-start
            answer = []
            metrics = engine.generate([{'role':'system','content':'Antworte auf Deutsch. Schreibe keine Gedankengänge.'},
                {'role':'user','content':'Erkläre in etwa 180 Wörtern, wie Pflanzen Sonnenlicht nutzen und warum sie Wasser benötigen.'}],
                320,.1,Context(),lambda text, stats: answer.append(text) if stats['status']=='complete' else None)
            record = {'device':device,'load_seconds':round(load,2),'rss_mb':round(psutil.Process(engine.process.pid).memory_info().rss/1e6,1),
                      **metrics, 'reply':answer[-1] if answer else ''}
            records.append(record); print(json.dumps(record,ensure_ascii=False),flush=True)
        finally: engine.unload()
    path = ROOT/'data/logs/fast-text-benchmark.json'
    path.write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')

if __name__ == '__main__': run()
