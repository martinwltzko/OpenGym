"""Adapt the existing Qwen3 TTS dialogue planner to OpenGym's local engine/jobs."""
import copy
import csv
import hashlib
import io
import json
import stat
import threading
import time
import uuid
import wave
import zipfile
from pathlib import Path
from .pixelcrusher import parse_dialogue, build_batch_plan
from .batch_delta import render_key

LANGUAGES=['German','English','French','Spanish','Italian','Portuguese','Chinese','Japanese','Korean','Russian','Auto']
SPEAKERS=['Ryan','Vivian','Serena','Aiden','Eric','Dylan','Uncle_Fu','Ono_Anna','Sohee']


def direction(settings,line):
    base=settings.get('instruct','').strip();description=line.get('description','').strip()[:300]
    if not description or description.casefold()==line['source_text'].casefold(): return base
    return (base.rstrip('. ')+'. ' if base else '')+'For this line: '+description


class Batch:
    def __init__(self, context):
        self.context=context;self.data=context.data;self.lock=threading.RLock()
        (self.data/'imports').mkdir(exist_ok=True);(self.data/'history').mkdir(exist_ok=True)
        self.migrate_outputs()

    def media_url(self,name):return '/api/media/plugins/'+self.context.id+'/'+name

    def migrate_outputs(self):
        """Move only files proven to belong to these plugin batch records."""
        moved={}
        for record in self.history():
            names=[row['file'] for row in record.get('results',[])]+['batch-'+record['id']+'.zip']
            for name in names:
                if Path(name).name!=name:continue
                old=self.context.root/'outputs/TTS'/name;new=self.context.outputs/name
                if not old.is_file() or new.exists():continue
                if old.suffix=='.wav':
                    try:meta=json.loads(old.with_suffix('.meta').read_text(encoding='utf-8'))
                    except (OSError,ValueError):continue
                    if meta.get('batch_id')!=record['id']:continue
                old.replace(new);moved[str(old)]=str(new)
                moved['/api/media/TTS/'+name]=self.media_url(name)
                if old.with_suffix('.meta').is_file():old.with_suffix('.meta').replace(new.with_suffix('.meta'))
        if moved:
            def rewrite(value):
                if isinstance(value,str):return moved.get(value,value)
                if isinstance(value,list):return [rewrite(row) for row in value]
                if isinstance(value,dict):return {key:rewrite(row) for key,row in value.items()}
                return value
            with self.context.jobs.lock:
                self.context.jobs.state=rewrite(self.context.jobs.state);self.context.jobs._save()
            from app.gallery_groups import GalleryGroups
            groups=GalleryGroups(self.context.root/'data/opengym.sqlite3')
            with groups.store.connect() as db:
                for old,new in moved.items():
                    if old.startswith('/api/media/TTS/'):
                        name=old.rsplit('/',1)[1]
                        db.execute('UPDATE gallery_members SET image=? WHERE image=?',('plugins/'+self.context.id+'/'+name,'TTS/'+name))

    def _path(self, kind, identity, suffix='.json'):
        if not isinstance(identity,str) or len(identity)!=32 or any(c not in '0123456789abcdef' for c in identity):
            raise ValueError('Ungültige Batch-ID.')
        return self.data/kind/(identity+suffix)

    @staticmethod
    def save(path,value):
        temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');temporary.replace(path)

    def upload(self, name, raw):
        preview=parse_dialogue(raw,name);identity=uuid.uuid4().hex
        self._path('imports',identity,Path(name).suffix.lower()).write_bytes(raw)
        self.save(self._path('imports',identity),preview)
        return {'import':identity,'preview':preview}

    def history(self):
        result=[]
        for path in (self.data/'history').glob('*.json'):
            try:result.append(json.loads(path.read_text(encoding='utf-8')))
            except (OSError,ValueError):continue
        return sorted(result,key=lambda row:row['created_at'],reverse=True)

    def _busy(self, record):
        state=self.context.jobs.state
        live=([state] if state.get('active') else [])+state.get('queue',[])
        if record.get('job_id'):
            return any(job.get('id')==record['job_id'] for job in live)
        # Older records predate the explicit job reference. Match conservatively.
        return any(job.get('model')=='TTS Batch' and job.get('prompt')==record.get('source_name') for job in live)

    def _safe_file(self, path, base):
        """Validate every existing component, including Windows junctions, before deletion."""
        root=self.context.root.absolute();base=Path(base).absolute();path=Path(path).absolute()
        if not base.is_relative_to(root) or not path.is_relative_to(base) or path==base:
            raise ValueError('Ungültiger Batch-Dateipfad.')
        for part in [root,*[root.joinpath(*path.relative_to(root).parts[:i]) for i in range(1,len(path.relative_to(root).parts)+1)]]:
            try:info=part.lstat()
            except FileNotFoundError:continue
            if stat.S_ISLNK(info.st_mode) or getattr(info,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0x400):
                raise ValueError('Verknüpfte Batch-Dateipfade können nicht gelöscht werden.')
        if not path.resolve().is_relative_to(base.resolve()) or (path.exists() and not path.is_file()):
            raise ValueError('Ungültiger Batch-Dateipfad.')
        return path

    @staticmethod
    def _audio_name(name):
        if not isinstance(name,str) or any(c in name for c in '/\\:') or Path(name).name!=name or Path(name).suffix.lower()!='.wav':
            raise ValueError('Ungültige Batch-Audiodatei.')
        return name

    def delete(self, identity):
        with self.context.jobs.lock,self.lock:
            record_path=self._safe_file(self._path('history',identity),self.data/'history')
            if not record_path.is_file():raise ValueError('Batch wurde bereits gelöscht.')
            record=json.loads(record_path.read_text(encoding='utf-8'))
            if record.get('id')!=identity:raise ValueError('Ungültige Batch-ID.')
            if self._busy(record):raise ValueError('Laufenden oder wartenden Batch zuerst abbrechen.')
            others=[row for row in self.history() if row.get('id')!=identity]
            shared={self._audio_name(row['file']) for batch in others for row in batch.get('results',[])}
            shared.update(self._audio_name(name) for batch in others for name in batch.get('reused_files',[]))
            names={self._audio_name(row['file']) for row in record.get('results',[])}
            names.update(self._audio_name(name) for name in record.get('reused_files',[]))
            # Include a clip written just before an interrupted worker saved its record.
            for metadata in self.context.outputs.glob('*.meta'):
                self._safe_file(metadata,self.context.outputs)
                try:info=json.loads(metadata.read_text(encoding='utf-8'))
                except (OSError,ValueError):continue
                if info.get('batch_id')==identity:names.add(self._audio_name(metadata.with_suffix('.wav').name))
            targets=[]
            for name in names-shared:
                audio=self.context.outputs/name
                targets.extend([(audio,self.context.outputs),(audio.with_suffix('.meta'),self.context.outputs)])
            targets.extend((self.context.outputs/name,self.context.outputs) for name in ('batch-'+identity+'.zip','batch-'+identity+'.zip.part'))
            import_id=record.get('import');self._path('imports',import_id)
            import_deleted=not any(row.get('import')==import_id for row in others)
            if import_deleted:
                targets.extend((self._path('imports',import_id,extension),self.data/'imports') for extension in ('.json','.csv','.xml','.tmp'))
            targets.append((record_path,self.data/'history'))
            # Complete validation before touching any file, then revalidate each unlink.
            for path,base in targets:self._safe_file(path,base)
            deleted=0
            for path,base in targets:
                safe=self._safe_file(path,base)
                if safe.is_file():safe.unlink();deleted+=1
            return {'deleted':identity,'import':import_id,'import_deleted':import_deleted,
                    'deleted_files':deleted,'retained_files':len(names&shared)}

    def prepare(self,data):
        preview=json.loads(self._path('imports',data.get('import')).read_text(encoding='utf-8'))
        language=data.get('language','German')
        if language not in LANGUAGES: raise ValueError('Nicht unterstützte Sprache.')
        settings={};references={}
        from app.api import voice_profile
        for actor in preview['actors']:
            source=(data.get('actors') or {}).get(actor['id'],{})
            mode=source.get('mode','preset');speaker=source.get('speaker','Ryan');instruct=str(source.get('instruct','')).strip()
            if mode not in ('preset','design','clone','mute') or speaker not in SPEAKERS or len(instruct)>500:
                raise ValueError('Ungültige Stimme für '+actor['name'])
            if mode=='design' and not instruct:raise ValueError('Bitte die Stimme für '+actor['name']+' beschreiben.')
            settings[actor['id']]={'mode':mode,'speaker':speaker,'instruct':instruct,'profile':source.get('profile')}
            if mode=='clone':
                profile=voice_profile(source.get('profile'))
                reference=self.context.root/'inference/TTS/voices'/(profile['id']+'.wav')
                if not reference.is_file():raise ValueError('Referenzaufnahme fehlt: '+actor['name'])
                references[actor['id']]=reference
                settings[actor['id']].update(reference_text=profile['transcript'])
        replacements={}
        for variable in preview['variables']:
            values=(data.get('replacements') or {}).get(variable['token'],[])
            if not isinstance(values,list) or any(not isinstance(v,str) or len(v)>300 for v in values):
                raise ValueError('Variablenwerte: eine Zeile je Wert, höchstens 300 Zeichen.')
            replacements[variable['token']]=list(dict.fromkeys(' '.join(v.split()) for v in values if v.strip()))
        plan=build_batch_plan(preview,settings,replacements)
        provider=self.context.models.spec('speech',data.get('model'))['id']
        candidates={}
        for batch in self.history():
            for row in batch.get('results',[]):
                if row.get('status')!='generated' or row.get('provider')!=provider:continue
                name=row.get('file','');path=self.context.outputs/name
                if Path(name).name!=name:continue
                try:
                    with wave.open(str(path),'rb') as stream:
                        if not stream.getnframes():continue
                except (OSError,wave.Error):continue
                candidates.setdefault(row['render_key'],row)
        digests={actor:hashlib.sha256(path.read_bytes()).hexdigest() for actor,path in references.items()}
        for line in plan['selected']:
            actor=line['actor_id'];voice=settings[actor]
            line['direction']=direction(voice,line) if voice['mode']!='clone' else ''
            line['render_key']=render_key(line,voice,language,line['direction'],digests.get(actor))
            if line['render_key'] in candidates:line['reuse']=candidates[line['render_key']]
        plan['reused']=sum('reuse' in row for row in plan['selected'])
        plan['to_generate']=plan['total']-plan['reused']
        return preview,settings,replacements,references,plan,provider

    def call(self, action, data):
        # Admission and deletion share one lock order; queued reuse references cannot race deletion.
        with self.context.jobs.lock,self.lock:
            return self._call(action,data)

    def _call(self, action, data):
        if action=='history':return {'items':[dict(row,can_delete=not self._busy(row)) for row in self.history()]}
        if action=='delete':return self.delete(data.get('id'))
        if action=='setup':
            batch=json.loads(self._path('history',data.get('id')).read_text(encoding='utf-8'))
            preview=json.loads(self._path('imports',batch['import']).read_text(encoding='utf-8'))
            return {'batch':batch,'preview':preview}
        if action not in ('plan','generate'):raise ValueError('Unbekannte Plugin-Aktion.')
        with self.lock:prepared=self.prepare(data)
        preview,settings,replacements,references,plan,provider=prepared
        summary={key:plan[key] for key in ('total','reused','to_generate')}|{'skipped':len(plan['skipped'])}
        if action=='plan':return summary
        if not plan['total']:raise ValueError('Keine fertigen Zeilen. Stimmen oder Variablen ergänzen.')
        engine=self.context.models.engine('speech',provider)
        if plan['to_generate'] and not engine.installed():raise ValueError('Bitte zuerst das TTS-Modell installieren.')
        identity=uuid.uuid4().hex
        queue_items=[]
        for index,line in enumerate(plan['selected']):
            line['_queue_id']=str(index)
            queue_items.append({'id':str(index),'label':line['filename'],'text':line['text'][:160],
                'status':'reused' if 'reuse' in line else 'queued',
                'url':self.media_url(line['reuse']['file']) if 'reuse' in line else None})
        record={'id':identity,'import':data['import'],'source_name':preview['source_name'],'created_at':time.time(),
            'status':'queued','provider':provider,'language':data.get('language','German'),'actors':settings,
            'replacements':replacements,'skipped_lines':plan['skipped'],'results':[],
            'reused_files':[line['reuse']['file'] for line in plan['selected'] if 'reuse' in line],**summary}
        path=self._path('history',identity);self.save(path,record)

        def work(context):
            with self.lock:
                record['status']='running';record['job_id']=context.job_id;self.save(path,record)
            def publish():
                files=[str(self.context.outputs/row['file']) for row in record['results']]
                context.publish('TTS Batch',[],files,f"{len(record['results'])}/{plan['total']} Zeilen",0)
            try:
                self.context.prepare(engine)
                todo=[]
                for line in plan['selected']:
                    context.check()
                    if 'reuse' in line:
                        record['results'].append(dict(line['reuse'],filename=line['filename'],reused=True));continue
                    voice=settings[line['actor_id']]
                    todo.append(dict(mode=voice['mode'],speaker=voice['speaker'],instruct=line['direction'],
                        text=line['text'],language=record['language'],reference=str(references.get(line['actor_id'],'')),
                        reference_text=voice.get('reference_text',''),batch_id=identity,batch_line=line))
                todo.sort(key=lambda row:row['mode'])
                self.save(path,record);publish()
                if todo:
                    owner=self
                    class Context:
                        def check(self):context.check()
                        def item(self,identity,**changes):context.item(identity,**changes)
                        def report(self,value=0,desc='',**kwargs):
                            context.report((plan['reused']+value*len(todo))/plan['total'],desc=f"Batch · {len(record['results'])}/{plan['total']} · {desc}")
                        def clip(self,clip):
                            item=clip['metadata'];line=item['batch_line']
                            context.item(line['_queue_id'],status='completed',url=owner.media_url(Path(clip['path']).name))
                            record['results'].append({**{key:line.get(key) for key in ('filename','actor','actor_id','conversation','conversation_id','entry_id','text','source_text','description','variant','render_key','direction')},
                                'status':'generated','provider':provider,'file':Path(clip['path']).name,'duration_seconds':item['duration'],'reused':False})
                            owner.save(path,record);publish()
                    engine.generate({'batch_items':todo,'batch_size':1,'output_plugin':self.context.id},Context())
                record['status']='completed';self.save(path,record);publish()
            except BaseException as error:
                from app.jobs import JobCancelled
                record['status']='cancelled' if isinstance(error,JobCancelled) else 'failed'
                record['error']=str(error);self.save(path,record);raise
        def cancel_queued():
            with self.lock:
                record['status']='cancelled';self.save(path,record)
        try:
            result=self.context.jobs.submit('TTS Batch',preview['source_name'],0,work,engine.unload,kind='audio',items=queue_items,on_cancel=cancel_queued)
            record['job_id']=result.get('submission',{}).get('id') or result['id'];self.save(path,record)
            return result
        except Exception as error:
            record['status']='failed';record['error']=str(error);self.save(path,record);raise

    def download(self, token):
        with self.lock:
            return self._download(token)

    def _download(self, token):
        record=json.loads(self._path('history',token).read_text(encoding='utf-8'))
        output=self.context.outputs/('batch-'+token+'.zip');output.parent.mkdir(parents=True,exist_ok=True)
        with self.lock,zipfile.ZipFile(output.with_suffix('.zip.part'),'w',zipfile.ZIP_DEFLATED) as archive:
            for row in record['results']:
                name=row['file'];source=self.context.outputs/name
                if Path(name).name==name and source.is_file():archive.write(source,row['filename'])
            for name,rows in [('manifest.csv',record['results']),('manual_lines.csv',record['skipped_lines'])]:
                stream=io.StringIO();fields=list(dict.fromkeys(key for row in rows for key in row)) or ['status']
                writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader();writer.writerows(rows)
                archive.writestr(name,'\ufeff'+stream.getvalue())
            archive.writestr('batch.json',json.dumps(record,ensure_ascii=False,indent=2))
            extension=Path(record['source_name']).suffix.lower()
            archive.write(self._path('imports',record['import'],extension),'source'+extension)
        output.with_suffix('.zip.part').replace(output)
        return output


def create(context):return Batch(context)
