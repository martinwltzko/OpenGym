"""Small, cancellable native Colibri checks through OpenGym's shared inference queue."""
import copy
import json
import threading
import time
from pathlib import Path

from app.paths import PROJECT


class ColibriTests:
    def __init__(self,studio,path=None):
        self.studio=studio;self.path=Path(path or PROJECT/'data/colibri-tests.json');self.lock=threading.RLock()
        try:self.records=json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError,ValueError):self.records={}
        for record in self.records.values():
            if record['status'] in ('queued','running'):record.update(status='interrupted',error='OpenGym wurde beendet.')

    def snapshot(self):
        with self.lock:return copy.deepcopy(self.records)

    def save(self,identity,**changes):
        with self.lock:
            self.records.setdefault(identity,{}).update(changes)
            self.path.parent.mkdir(parents=True,exist_ok=True);temporary=self.path.with_suffix('.tmp')
            temporary.write_text(json.dumps(self.records,indent=2,ensure_ascii=False)+'\n',encoding='utf-8');temporary.replace(self.path)

    def submit(self,identity):
        spec=self.studio.models.spec(identity=identity)
        if spec['adapter']!='app.models.adapters:colibri':raise ValueError('Bitte ein Colibri-Modell auswählen.')
        engine=self.studio.models.engine(identity=identity)
        if not engine.installed():raise ValueError(engine.download_status())
        with self.studio.jobs.lock:
            if self.records.get(identity,{}).get('status') in ('queued','running'):return {'queued':True}
            self.save(identity,status='queued',error='',result=None,started_at=None,finished_at=None)
            def cancelled():self.save(identity,status='cancelled',finished_at=time.time())
            def work(job):
                started=time.monotonic();self.save(identity,status='running',started_at=time.time())
                try:
                    self.studio.prepare_engine(engine);job.check()
                    if engine.family=='laya':
                        result=engine.decide('The customer was billed twice and requests a refund.',
                            {'department':{'type':'choice','instructions':'Which department should handle this request?',
                                'criteria':{'billing':'invoices, payments and refunds','technical':'software bugs and outages','other':'everything else'}}},job)
                        answer=result['answers'].get('department',{})
                        passed=answer.get('choice')=='billing'
                        message='Laya: '+str(answer.get('choice','?'))+' · '+str(round(100*answer.get('confidence',0),1))+' %'
                    else:
                        content=[]
                        metrics=engine.generate([{'role':'user','content':'Reply with exactly: OpenGym ready'}],32,0,job,
                            lambda text,stats:content.append(text) if stats['status']=='complete' else None)
                        result={'text':content[-1] if content else '', 'metrics':metrics}
                        passed='opengym ready' in result['text'].lower();message=result['text'][:200]
                    job.check()
                    self.save(identity,status='completed',result=result,passed=passed,seconds=round(time.monotonic()-started,2),finished_at=time.time())
                    job.publish('Colibri',[],[],message,0)
                except Exception as error:
                    self.save(identity,status='cancelled' if job.cancelled.is_set() else 'failed',error=str(error)[:500],finished_at=time.time())
                    raise
                finally:engine.unload()
            try:
                result=self.studio.jobs.submit(spec['label'],'Colibri · Funktionstest',0,work,engine.unload,kind='decision',on_cancel=cancelled)
                self.save(identity,job_id=result.get('submission',result)['id'])
            except Exception as error:
                self.save(identity,status='failed',error=str(error)[:500]);raise
            return {'queued':True}
