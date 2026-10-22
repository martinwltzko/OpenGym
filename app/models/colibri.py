"""Owned loopback-only Colibri workers; local checkpoint paths may live on another disk."""
import atexit
import json
import os
import queue
import secrets
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import requests

from app.paths import PROJECT

PACKAGE=PROJECT/'inference/Colibri'
FAMILIES={'deepseek_v4':('deepseek','deepseek-v4-colibri','deepseek_v4.exe'),
          'laya':('laya','laya','laya.exe')}


class ColibriEngine:
    supports_json_schema = False
    def __init__(self,weights,family='deepseek_v4',ram_gb=24,context_size=4096,threads=8,backend='auto',**unused):
        if unused or family not in FAMILIES or backend not in ('auto','cpu','vulkan'):raise ValueError('Unbekannte Colibri-Konfiguration.')
        raw=str(weights)
        if not raw or '://' in raw or raw.startswith(('\\\\','//')):raise ValueError('Bitte einen lokalen Modellordner angeben.')
        path=Path(raw);self.model_path=(path if path.is_absolute() else PROJECT/path).resolve()
        self.family=family;self.ram_gb=int(ram_gb);self.context_size=int(context_size);self.threads=int(threads)
        self.backend='cpu'
        if family=='deepseek_v4' and backend!='cpu':
            try:
                import ctypes
                ctypes.WinDLL('vulkan-1.dll') if os.name=='nt' else ctypes.CDLL('libvulkan.so.1')
                self.backend='vulkan'
            except OSError:
                if backend=='vulkan':raise ValueError('Vulkan-Treiber nicht verfügbar.')
        if not 4<=self.ram_gb<=256 or not 512<=self.context_size<=32768 or not 1<=self.threads<=64:raise ValueError('Ungültige Colibri-Speicher- oder Kontextgrenze.')
        manifest_name,self.model_name,self.binary=FAMILIES[family]
        self.model_label='DeepSeek V4 Flash' if family=='deepseek_v4' else 'Laya'
        self.settings={'context_size':self.context_size,'threads':self.threads}
        self.supports_coding=family!='laya'
        self.manifest=json.loads((PACKAGE/(manifest_name+'-manifest.json')).read_text(encoding='utf-8'))
        self.lock=threading.RLock();self.process=self.job=self.log=None;self.url=None
        self.api_key=secrets.token_urlsafe(32);self.http=requests.Session();self.http.trust_env=False
        self.http.headers['Authorization']='Bearer '+self.api_key
        self._status=None;self._status_at=0
        atexit.register(self.unload)

    def status(self,refresh=False):
        # Settings polls often; do not rescan all 48 external shards on every request.
        if not refresh and self._status and time.monotonic()-self._status_at<3:return dict(self._status)
        expected=sum(item['size'] for item in self.manifest['files']);received=0;complete=0
        for item in self.manifest['files']:
            path=self.model_path/item['path']
            try:
                size=path.stat().st_size
                if size==item['size']:complete+=1;received+=size
                else:received+=min(size,item['size'])
            except OSError:
                try:
                    # On Windows a live curl .part can stat as zero bytes.
                    with path.with_name(path.name+'.part').open('rb') as stream:received+=min(stream.seek(0,2),item['size'])
                except OSError:pass
        weights_ready=complete==len(self.manifest['files'])
        runtime_ready=all((PACKAGE/'runtime'/name).is_file() for name in ('coli',self.binary))
        receipt=PACKAGE/'runtime-ready.json'
        if not receipt.is_file():runtime_ready=False
        config_ok=False
        if weights_ready:
            try:
                config=json.loads((self.model_path/('config.json' if self.family=='deepseek_v4' else 'encoder/config.json')).read_text(encoding='utf-8'))
                config_ok=config.get('model_type')==('deepseek_v4' if self.family=='deepseek_v4' else 'modernbert')
            except (OSError,ValueError):pass
        state={'installed':weights_ready and runtime_ready and config_ok,'weights_ready':weights_ready,
            'runtime_ready':runtime_ready,'family':self.family,'received_bytes':received,'total_bytes':expected,
            'complete_files':complete,'total_files':len(self.manifest['files']),
            'loaded':bool(self.process and self.process.poll() is None),'path':str(self.model_path),
            'ram_gb':self.ram_gb,'context_size':self.context_size}
        state['backend']=self.backend
        self._status,self._status_at=state,time.monotonic();return dict(state)

    def installed(self):return self.status()['installed']

    def download_status(self):
        s=self.status()
        if s['installed']:return ''
        if s['weights_ready'] and not s['runtime_ready']:return 'Colibri-Runtime fehlt. In Einstellungen installieren.'
        if s['weights_ready']:return 'Der Modellordner passt nicht zur gewählten Colibri-Architektur.'
        return f"Lokale Gewichte: {s['received_bytes']/1e9:.1f} / {s['total_bytes']/1e9:.1f} GB · {s['complete_files']}/{s['total_files']} Dateien"

    def environment(self):
        env=os.environ.copy()
        # No inherited networking, engine tuning, cluster or model destinations.
        for key in list(env):
            if key.startswith(('COLI_','CLUSTER_','V4_','DSV4_','CUDA_DENSE')):env.pop(key)
        cache=PACKAGE/'cache'/self.family;cache.mkdir(parents=True,exist_ok=True)
        temporary=cache/'temp';temporary.mkdir(exist_ok=True)
        env.update(COLI_API_KEY=self.api_key,COLI_MMAP='1',OMP_NUM_THREADS=str(self.threads),
            PYTHONUTF8='1',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',COLI_NO_COLOR='1',
            TEMP=str(temporary),TMP=str(temporary),XDG_CACHE_HOME=str(cache),
            V4_PREFIX_CKPT_DISK='0',COLI_V4_SAVE_USAGE='0',DSV4_CUDA='0',COLI_CUDA='0',
            COLI_VULKAN='1' if self.backend=='vulkan' else '0')
        return env

    def command(self,port):
        command=[sys.executable,'-u',str(PACKAGE/'runtime/coli'),'serve','--model',str(self.model_path),
            '--host','127.0.0.1','--port',str(port),'--model-id',self.model_name,'--kv-slots','1','--max-queue','0']
        if self.family!='laya':command+=['--gpu','none','--ram',str(self.ram_gb),'--ctx',str(self.context_size),'--no-think']
        return command

    def ensure(self,context):
        if self.process and self.process.poll() is None:return
        self.unload()
        if not self.status(refresh=True)['installed']:raise ValueError(self.download_status())
        context.check();context.report(0,desc='Colibri prüft die lokalen Gewichte …')
        self.preflight(context)
        context.report(0,desc='Colibri lädt '+self.model_label+' …')
        with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
        self.url='http://127.0.0.1:'+str(port)
        logs=PROJECT/'data/logs';logs.mkdir(parents=True,exist_ok=True)
        self.log=(logs/('colibri-'+self.family+'.log')).open('a',encoding='utf-8')
        try:
            self.process=subprocess.Popen(self.command(port),cwd=PACKAGE/'runtime',env=self.environment(),
                stdin=subprocess.DEVNULL,stdout=self.log,stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            from llm_engine import ProcessJob
            self.job=ProcessJob(self.process)
            deadline=time.monotonic()+600
            while time.monotonic()<deadline:
                context.check()
                if self.process.poll() is not None:raise RuntimeError('Colibri konnte nicht starten. data/logs/colibri-'+self.family+'.log prüfen.')
                try:
                    result=self.http.get(self.url+'/v1/models',timeout=1)
                    if result.status_code==200:
                        models=result.json().get('data',[])
                        if any(item.get('id')==self.model_name for item in models):return
                        raise RuntimeError('Unerwarteter Colibri-Prozess am lokalen Port.')
                except requests.RequestException:pass
                context.cancelled.wait(.2)
            raise RuntimeError('Colibri-Ladezeit überschritten. Logs prüfen.')
        except BaseException:self.unload();raise

    def preflight(self,context):
        command=[sys.executable,'-u',str(PACKAGE/'runtime/coli'),'doctor','--model',str(self.model_path),'--json']
        if self.family!='laya':command+=['--deep','--gpu','none','--ram',str(self.ram_gb),'--ctx',str(self.context_size)]
        process=subprocess.Popen(command,cwd=PACKAGE/'runtime',env=self.environment(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,
            text=True,encoding='utf-8',errors='replace',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        owned=None
        try:
            from llm_engine import ProcessJob
            owned=ProcessJob(process);deadline=time.monotonic()+90
            while True:
                context.check()
                if time.monotonic()>deadline:raise TimeoutError('Colibri-Diagnose dauert zu lange.')
                try:stdout,stderr=process.communicate(timeout=.2);break
                except subprocess.TimeoutExpired:pass
        finally:
            if owned:owned.close()
            if process.poll() is None:process.kill();process.wait(5)
        context.check()
        try:report=json.loads(stdout)
        except ValueError:raise RuntimeError('Colibri-Diagnose lieferte kein gültiges Ergebnis: '+stderr[-300:])
        if process.returncode:
            failures=[check['summary'] for check in report.get('checks',[]) if check['status']=='fail']
            raise ValueError('Colibri-Prüfung fehlgeschlagen: '+'; '.join(failures)[:600])
        return report

    def _request(self,payload,context,update=None):
        path='/v1/systemone' if self.family=='laya' else '/v1/chat/completions'
        events=queue.Queue();stopped=threading.Event();response_box=[]
        def receive():
            try:
                with self.http.post(self.url+path,json=payload,stream=True,timeout=(10,600)) as response:
                    response_box.append(response)
                    if response.status_code!=200:raise RuntimeError('Colibri: '+response.text[:500])
                    if self.family=='laya':events.put(('result',response.json()))
                    else:
                        for line in response.iter_lines(chunk_size=1):
                            if stopped.is_set():return
                            if not line.startswith(b'data: '):continue
                            if line[6:]==b'[DONE]':break
                            events.put(('data',json.loads(line[6:])))
                    events.put(('done',None))
            except Exception as error:events.put(('error',error))
        receiver=threading.Thread(target=receive,daemon=True,name='colibri-response');receiver.start()
        text='';usage={};started=time.monotonic();first=None;last=0;count=0;result=None
        try:
            while True:
                context.check()
                try:event,data=events.get(timeout=.2)
                except queue.Empty:continue
                if event=='error':raise data
                if event=='done':break
                if event=='result':result=data;continue
                if data.get('error'):raise RuntimeError(str(data['error']))
                usage=data.get('usage') or usage
                for choice in data.get('choices',[]):
                    delta=choice.get('delta',{}).get('content') or ''
                    if delta:first=first or time.monotonic();text+=delta;count+=1
                if update and time.monotonic()-last>.15:
                    update(text,{'status':'streaming'});last=time.monotonic()
                    context.report(min(.95,.1+.85*count/max(1,payload['max_tokens'])),desc=f'Colibri schreibt · {count} Tokens')
            if self.family=='laya':
                if not isinstance(result,dict) or not isinstance(result.get('answers'),dict):raise RuntimeError('Ungültige Colibri-Entscheidungsantwort.')
                return result
            if not text.strip():raise RuntimeError('Colibri hat keine Antwort erzeugt.')
            tokens=usage.get('completion_tokens',count);seconds=time.monotonic()-started
            metrics={'status':'complete','tokens':tokens,'seconds':round(seconds,2),'prompt_tokens':usage.get('prompt_tokens'),
                'tokens_per_second':round(tokens/max(.01,time.monotonic()-(first or started)),2),'first_token_seconds':round(first-started,2) if first else None}
            update(text,metrics);return metrics
        except BaseException:self.unload();raise
        finally:
            stopped.set()
            for response in response_box:response.close()
            receiver.join(2)

    def generate(self,messages,max_tokens,temperature,context,update,response_format=None):
        if self.family=='laya':raise ValueError('Laya trifft Entscheidungen und ist kein Chatmodell.')
        if response_format is not None:raise ValueError('DeepSeek/Colibri unterstützt keine erzwungene JSON-Grammatik. Bitte ein anderes Instruct-Modell wählen.')
        with self.lock:
            self.ensure(context);context.check()
            return self._request({'model':self.model_name,'messages':messages,'stream':True,
                'stream_options':{'include_usage':True},'max_tokens':max_tokens,'temperature':temperature},context,update)

    def decide(self,state,questions,context):
        if self.family!='laya':raise ValueError('Bitte ein Entscheidungsmodell auswählen.')
        if not isinstance(questions,dict) or not 1<=len(questions)<=8:raise ValueError('Bitte 1–8 Entscheidungsfragen angeben.')
        with self.lock:
            self.ensure(context);context.report(.1,desc='Laya prüft die Optionen …')
            return self._request({'model':self.model_name,'state':state,'questions':questions},context)

    def unload(self):
        with self.lock:
            process,job=self.process,self.job
            self.process=self.job=None;self._status=None
            if job:job.close()  # kills the gateway AND its native engine on Windows
            if process and process.poll() is None:
                process.terminate()
                try:process.wait(5)
                except subprocess.TimeoutExpired:process.kill();process.wait(5)
            if self.log:self.log.close();self.log=None
            return 'Colibri wurde aus dem Speicher freigegeben.'
