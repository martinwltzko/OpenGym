"""Lazy sequential MOSS batches: fixed queue/RAM cost regardless of requested count."""
import copy
import csv
import io
import json
import math
import re
import secrets
import shutil
import sqlite3
import threading
import time
import uuid
import zipfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

RATIOS=('1:1','3:2','2:3','16:9','9:16','4:3','3:4')
ACTIVE={'queued','running'}


def integer(value, label, minimum=1):
    if isinstance(value,bool) or not re.fullmatch(r'[0-9]+',str(value)):
        raise ValueError(label+' muss eine ganze Zahl sein.')
    try:result=int(value)
    except ValueError:raise ValueError(label+' ist ungültig.') from None
    if result<minimum:raise ValueError(label+' muss mindestens '+str(minimum)+' sein.')
    return result


def dimensions(size,ratio):
    width,height=map(int,ratio.split(':'))
    return max(16,round(math.sqrt(size*size*width/height)/16)*16),max(16,round(math.sqrt(size*size*height/width)/16)*16)


def write_json(path,value):
    temporary=path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for attempt in range(6):
        try:temporary.replace(path);return
        except PermissionError:
            if attempt==5:raise
            time.sleep(.025*(attempt+1))


class Service:
    def __init__(self,context):
        self.context=context;self.lock=threading.RLock();self.path=context.data/'batches.sqlite3'
        from app.privacy import get_vault
        from app.gallery_groups import GalleryGroups
        self.vault=get_vault(context.root);self.groups=GalleryGroups(context.root/'data/opengym.sqlite3')
        with self.connect() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS batches(
                id TEXT PRIMARY KEY,created_at REAL NOT NULL,updated_at REAL NOT NULL,
                status TEXT NOT NULL,config TEXT NOT NULL,completed TEXT NOT NULL DEFAULT '0',
                job_id TEXT,group_id TEXT,error TEXT NOT NULL DEFAULT '');
                CREATE TABLE IF NOT EXISTS images(batch TEXT NOT NULL,ordinal TEXT NOT NULL,
                status TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(batch,ordinal));''')
            db.execute("UPDATE batches SET status='interrupted' WHERE status IN ('queued','running')")
            db.execute("UPDATE images SET status='interrupted' WHERE status='running'")

    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path,timeout=15);db.row_factory=sqlite3.Row
        try:
            with db:yield db
        finally:db.close()

    def batch(self,identity):
        if not isinstance(identity,str) or not re.fullmatch('[a-f0-9]{32}',identity):raise ValueError('Serie nicht verfügbar.')
        with self.connect() as db:row=db.execute('SELECT * FROM batches WHERE id=?',(identity,)).fetchone()
        if row is None:raise ValueError('Serie nicht verfügbar.')
        result=dict(row);result['config']=json.loads(result['config']);return result

    def change(self,identity,**values):
        allowed={'status','completed','job_id','group_id','error'}
        if set(values)-allowed:raise ValueError('Ungültige Änderung.')
        values['updated_at']=time.time()
        with self.connect() as db:
            db.execute('UPDATE batches SET '+','.join(key+'=?' for key in values)+' WHERE id=?',(*values.values(),identity))

    def image(self,identity,index):
        with self.connect() as db:row=db.execute('SELECT payload FROM images WHERE batch=? AND ordinal=?',(identity,str(index))).fetchone()
        return json.loads(row[0]) if row else None

    def save_image(self,identity,index,item,status):
        item=dict(item,status=status)
        with self.connect() as db:db.execute('INSERT OR REPLACE INTO images VALUES (?,?,?,?)',
            (identity,str(index),status,json.dumps(item,ensure_ascii=False)))
        return item

    def scopes(self,batch):
        scope='space:'+str(batch.get('group_id'))
        return [scope] if batch.get('group_id') and self.vault.protected(scope) else []

    def require(self,batch):
        for scope in self.scopes(batch):self.vault.require(scope)

    def options(self):
        models=[]
        for item in self.context.models.snapshot()['providers']:
            if item.get('installed') and 'text_to_image' in item['capabilities']:
                spec=self.context.models.spec('text_to_image',item['id'])
                if spec['adapter']=='app.models.adapters:moss':models.append({'id':item['id'],'label':item['label']})
        return {'models':models,'ratios':list(RATIOS)}

    def config(self,data):
        entries=data.get('prompts')
        if not isinstance(entries,list) or not 1<=len(entries)<=1000:raise ValueError('Bitte 1 bis 1.000 Prompts hinzufügen.')
        prompts=[]
        for entry in entries:
            if not isinstance(entry,dict) or not isinstance(entry.get('prompt'),str):raise ValueError('Ungültiger Prompt.')
            prompt=entry['prompt'].strip();ratio=entry.get('ratio') or 'auto'
            if not 1<=len(prompt)<=4000 or ratio not in (*RATIOS,'auto'):raise ValueError('Prompt oder Seitenverhältnis ist ungültig.')
            prompts.append({'prompt':prompt,'ratio':ratio})
        if sum(len(p['prompt']) for p in prompts)>200000:raise ValueError('Die Prompt-Liste ist zu groß.')
        size=integer(data.get('size',1024),'Qualität');steps=integer(data.get('steps',50),'Schritte')
        count=integer(data.get('count',1),'Bildanzahl');ratio=data.get('ratio','auto')
        if size not in (512,768,1024) or not 1<=steps<=100 or ratio not in (*RATIOS,'auto'):raise ValueError('Ungültige Bildparameter.')
        name=str(data.get('name','')).strip() or 'MOSS Shuffle · '+datetime.now().strftime('%d.%m. %H:%M')
        if len(name)>80:raise ValueError('Der Ordnername darf höchstens 80 Zeichen haben.')
        spec=self.context.models.spec('text_to_image',data.get('model') or 'moss-sft')
        if spec['adapter']!='app.models.adapters:moss':raise ValueError('Bitte ein MOSS-Modell auswählen.')
        return {'name':name,'model':spec['id'],'model_label':spec['label'],'size':size,'steps':steps,
                'count':str(count),'ratio':ratio,'prompts':prompts}

    def generate(self,data):
        config=self.config(data);engine=self.context.models.engine('text_to_image',config['model'])
        if not engine.installed():raise ValueError('Bitte zuerst MOSS installieren.')
        identity=uuid.uuid4().hex;now=time.time()
        with self.context.jobs.lock,self.lock:
            with self.connect() as db:db.execute('INSERT INTO batches(id,created_at,updated_at,status,config) VALUES (?,?,?,?,?)',
                (identity,now,now,'interrupted',json.dumps(config,ensure_ascii=False)))
            try:self.enqueue(identity,engine)
            except Exception:
                with self.connect() as db:db.execute('DELETE FROM batches WHERE id=?',(identity,))
                raise
        return {'id':identity,'queued':True,'count':config['count']}

    def enqueue(self,identity,engine=None):
        batch=self.batch(identity);self.require(batch)
        if self.scopes(batch):raise ValueError('Bitte den PIN-Schutz des Serienordners vor dem Fortsetzen entfernen.')
        if batch['status'] in ACTIVE:raise ValueError('Diese Serie ist bereits eingereiht.')
        if int(batch['completed'])>=int(batch['config']['count']):raise ValueError('Diese Serie ist bereits fertig.')
        engine=engine or self.context.models.engine('text_to_image',batch['config']['model'])
        if not engine.installed():raise ValueError('Bitte zuerst MOSS installieren.')
        # No per-image closures/items are allocated. Even a million images use one queue slot.
        self.change(identity,status='queued',error='')
        try:
            result=self.context.jobs.submit('MOSS Shuffle',batch['config']['name'],0,
                lambda job:self.work(identity,engine,job),engine.unload,kind='image',
                on_cancel=lambda:self.change(identity,status='cancelled'))
            self.change(identity,job_id=result.get('submission',result)['id'])
        except Exception:self.change(identity,status='interrupted');raise

    def work(self,identity,engine,job):
        with self.lock:batch=self.batch(identity);config=copy.deepcopy(batch['config'])
        index=int(batch['completed']);total=int(config['count'])
        try:
            self.change(identity,status='running');self.context.prepare(engine)
            while index<total:
                job.check();item=self.image(identity,index)
                if not item:
                    entry=secrets.choice(config['prompts'])
                    ratio=entry['ratio'] if entry['ratio']!='auto' else config['ratio']
                    if ratio=='auto':ratio=secrets.choice(RATIOS)
                    width,height=dimensions(config['size'],ratio)
                    item={'index':str(index),'prompt':entry['prompt'],'ratio':ratio,'seed':secrets.randbelow(2**32),
                          'width':width,'height':height}
                item=self.save_image(identity,index,item,'running')
                with self.context.jobs.lock:
                    if self.context.jobs.state['id']==job.job_id:self.context.jobs.state['preview']=None
                def progress(value=0,desc='',**kwargs):
                    job.report(index/total,desc=f'Bild {index+1}/{total} · {desc}')
                request={'prompt':item['prompt'],'negative_prompt':'','width':item['width'],'height':item['height'],
                    'steps':config['steps'],'cfg':3.0,'seed':item['seed'],'num_images':1,'offload':'sequential'}
                engine.validate(request)
                if not item.get('asset'):
                    paths,_,_=engine.generate(request,progress,preview=job.preview)
                    source=Path(paths[0]).resolve();outputs=(self.context.root/'outputs').resolve()
                    if source.parent!=outputs/'MOSS' or source.suffix!='.png' or not source.is_file():raise ValueError('Ungültige MOSS-Ausgabe.')
                    item['asset']=source.relative_to(outputs).as_posix()
                    self.save_image(identity,index,item,'running')
                asset=item['asset'];source=(self.context.root/'outputs'/asset).resolve()
                if source.parent!=(self.context.root/'outputs/MOSS').resolve() or not source.is_file():raise ValueError('Das erzeugte Bild ist nicht mehr verfügbar.')
                other=self.vault.scope_for(source)
                if other:self.vault.require(other);raise ValueError('Bitte den PIN-Schutz vor dem Fortsetzen entfernen.')
                metadata=json.loads(source.with_suffix('.meta').read_text(encoding='utf-8'))
                parameters=metadata.get('parameters',{})
                if isinstance(parameters,dict) and 'parameters' in parameters:parameters=parameters['parameters']
                if not isinstance(parameters,dict) or any(parameters.get(key)!=request[key] for key in ('prompt','seed','width','height','steps')):
                    raise ValueError('MOSS-Ausgabe stimmt nicht mit der gespeicherten Bildkonfiguration überein.')
                metadata['plugin_batch']={'plugin':self.context.id,'batch':identity,'index':index}
                metadata['shuffle']={'batch':identity,'image':str(index+1),'prompt':item['prompt'],
                    'ratio':item['ratio'],'seed':item['seed'],'steps':config['steps'],'size':config['size'],'model':config['model']}
                metadata['job_id']=job.job_id
                write_json(source.with_suffix('.meta'),metadata)
                group=self.groups.assign_batch(self.context.id,identity,config['name'],asset)
                if group:self.change(identity,group_id=group)
                target=self.context.outputs/f'{identity}_{index+1:02d}.png'
                temporary=target.with_suffix('.png.tmp');shutil.copyfile(source,temporary)
                write_json(target.with_suffix('.meta'),dict(metadata,source=asset));temporary.replace(target)
                item.update(output=target.name,url=f'/api/media/plugins/{self.context.id}/{target.name}')
                # Commit successful image + checkpoint together; a restart never repeats completed work.
                with self.connect() as db:
                    db.execute('UPDATE images SET status=?,payload=? WHERE batch=? AND ordinal=?',
                        ('completed',json.dumps(dict(item,status='completed'),ensure_ascii=False),identity,str(index)))
                    db.execute('UPDATE batches SET completed=?,updated_at=? WHERE id=?',(str(index+1),time.time(),identity))
                index+=1
                job.publish('MOSS Shuffle',[str(target)],[str(target),str(target.with_suffix('.meta'))],
                    f'Bild {index}/{total} gespeichert.',item['seed'])
                job.report(index/total,desc=f'Bild {index}/{total} gespeichert.')
            self.change(identity,status='completed',error='')
        except Exception as error:
            self.change(identity,status='cancelled' if job.cancelled.is_set() else 'failed',error='' if job.cancelled.is_set() else str(error)[:250])
            raise
        finally:engine.unload()

    def history(self,data):
        page=integer(data.get('page',1),'Seite')
        with self.lock,self.connect() as db:
            total=db.execute('SELECT COUNT(*) FROM batches').fetchone()[0]
            page=min(page,max(1,(total+9)//10));rows=db.execute('SELECT id FROM batches ORDER BY created_at DESC LIMIT 10 OFFSET ?',((page-1)*10,)).fetchall()
            batches=[]
            for row in rows:
                batch=self.batch(row['id']);scopes=self.scopes(batch);locked=any(not self.vault.allowed(scope) for scope in scopes)
                result={key:batch[key] for key in ('id','status','completed','created_at','job_id','group_id')}
                result.update(count=batch['config']['count'],name=batch['config']['name'],private_scopes=scopes,locked=locked)
                if locked:result.update(name='Geschützte Serie',error='')
                else:result.update(config=batch['config'],error=batch['error'])
                batches.append(result)
        state=self.context.jobs.snapshot();live=None
        if state.get('active') and any(batch['job_id']==state['id'] for batch in batches):
            preview=state.get('preview');live={'id':state['id'],'description':state['description'],'progress':state['progress']}
            active=next(batch for batch in batches if batch['job_id']==state['id'])
            item=self.image(active['id'],int(active['completed']))
            if item and not active['locked']:live.update(image_number=str(int(item['index'])+1),prompt=item['prompt'],ratio=item['ratio'],seed=item['seed'])
            if preview:live['preview']={key:preview[key] for key in ('revision','step','total')};live['preview']['url']='/api/preview?v='+preview['revision']
        return {'items':batches,'page':page,'pages':max(1,(total+9)//10),'live':live}

    def results(self,data):
        batch=self.batch(data.get('id'));self.require(batch);page=integer(data.get('page',1),'Seite')
        with self.connect() as db:
            total=db.execute("SELECT COUNT(*) FROM images WHERE batch=? AND status='completed'",(batch['id'],)).fetchone()[0]
            page=min(page,max(1,(total+23)//24))
            rows=db.execute("SELECT payload FROM images WHERE batch=? AND status='completed' ORDER BY length(ordinal) DESC,ordinal DESC LIMIT 24 OFFSET ?",(batch['id'],(page-1)*24)).fetchall()
        items=[]
        for row in rows:
            item=json.loads(row[0]);path=self.context.outputs/item['output'];scope=self.vault.scope_for(path)
            if scope:self.vault.require(scope)
            items.append(item)
        return {'items':items,'page':page,'pages':max(1,(total+23)//24),'total':total}

    def privacy_jobs(self,identity):
        try:return [self.batch(identity).get('job_id')]
        except ValueError:return []  # Images outlive a deliberately removed history entry.

    def forget(self,data):
        with self.context.jobs.lock,self.lock,self.connect() as db:
            if data.get('all_finished') is True:
                identities=[row[0] for row in db.execute("SELECT id FROM batches WHERE status NOT IN ('queued','running')")]
            else:
                batch=self.batch(data.get('id'))
                if batch['status'] in ACTIVE:raise ValueError('Bitte die Serie vor dem Entfernen stoppen.')
                identities=[batch['id']]
            for identity in identities:
                for suffix in ('.zip','.zip.tmp'):(self.context.outputs/(identity+suffix)).unlink(missing_ok=True)
                db.execute('DELETE FROM images WHERE batch=?',(identity,))
                db.execute('DELETE FROM batches WHERE id=?',(identity,))
        return {'removed':len(identities)}

    def upload(self,filename,raw):
        if not filename.lower().endswith('.csv'):raise ValueError('Bitte eine CSV-Datei auswählen.')
        try:text=raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            try:text=raw.decode('utf-16') if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else raw.decode('cp1252')
            except UnicodeError:raise ValueError('Die CSV-Kodierung konnte nicht gelesen werden.') from None
        try:
            sample=text[:8192]
            try:dialect=csv.Sniffer().sniff(sample,delimiters=',;\t')
            except csv.Error:dialect=csv.excel
            reader=csv.reader(io.StringIO(text),dialect=dialect,strict=True)
            rows=[row for row in reader if any(cell.strip() for cell in row)]
        except csv.Error:raise ValueError('Die CSV-Datei ist ungültig. Prompts mit Trennzeichen bitte in Anführungszeichen setzen.') from None
        if not rows:raise ValueError('Die CSV-Datei enthält keine Prompts.')
        headings=[cell.strip().casefold() for cell in rows[0]]
        prompt_names={'prompt','text','beschreibung'};ratio_names={'ratio','aspect_ratio','aspect ratio','format','seitenverhältnis'}
        header=any(value in prompt_names for value in headings)
        prompt_index=next((index for index,value in enumerate(headings) if value in prompt_names),0)
        ratio_index=next((index for index,value in enumerate(headings) if value in ratio_names),None) if header else 1
        entries=[]
        for number,row in enumerate(rows[1:] if header else rows,2 if header else 1):
            if len(row)>(len(headings) if header else 2):
                raise ValueError(f'CSV-Zeile {number}: Zu viele Spalten. Prompts mit Trennzeichen bitte in Anführungszeichen setzen.')
            prompt=row[prompt_index].strip() if prompt_index<len(row) else ''
            ratio=row[ratio_index].strip() if ratio_index is not None and ratio_index<len(row) else ''
            if ratio.casefold() in ('','auto','automatic','automatisch','random','zufällig'):ratio='auto'
            if not 1<=len(prompt)<=4000 or ratio not in (*RATIOS,'auto'):
                raise ValueError(f'CSV-Zeile {number}: Prompt oder Format ist ungültig.')
            entries.append({'prompt':prompt,'ratio':ratio})
        if not entries:raise ValueError('Die CSV-Datei enthält keine Prompts.')
        if len(entries)>1000 or sum(len(row['prompt']) for row in entries)>200000:raise ValueError('Die CSV-Liste ist zu groß (höchstens 1.000 Prompts).')
        return {'prompts':entries}

    def download(self,identity):
        with self.context.jobs.lock,self.lock:
            if self.context.jobs.state['active'] or self.context.jobs.waiting:
                raise ValueError('Bitte laufende Aufgaben vor dem ZIP-Export abschließen oder stoppen.')
            return self.archive(identity)

    def archive(self,identity):
        batch=self.batch(identity);self.require(batch)
        if batch['status'] in ACTIVE:raise ValueError('Bitte die Serie vor dem Export stoppen oder abschließen.')
        # Stream ordinary ZIPs to disk; protected exports are decrypted only in memory.
        from fastapi.responses import Response
        private=bool(self.scopes(batch));target=self.context.outputs/(identity+'.zip')
        buffer=io.BytesIO() if private else target.with_suffix('.zip.tmp')
        try:
            with zipfile.ZipFile(buffer,'w',zipfile.ZIP_DEFLATED) as archive,self.connect() as db:
                for row in db.execute("SELECT payload FROM images WHERE batch=? AND status='completed' ORDER BY length(ordinal),ordinal",(identity,)):
                    item=json.loads(row[0]);path=self.context.outputs/item['output']
                    if not path.is_file():continue
                    if self.vault.scope_for(path) and not private:raise ValueError('Bitte geschützte Bilder zuerst entsperren und einzeln exportieren.')
                    if private:
                        archive.writestr(path.name,self.vault.read(path));archive.writestr(path.with_suffix('.meta').name,self.vault.read(path.with_suffix('.meta')))
                    else:archive.write(path,path.name);archive.write(path.with_suffix('.meta'),path.with_suffix('.meta').name)
                archive.writestr('batch.json',json.dumps(batch['config'],ensure_ascii=False,indent=2))
        except Exception:
            if not private:buffer.unlink(missing_ok=True)
            raise
        if private:return Response(buffer.getvalue(),media_type='application/zip',headers={'Content-Disposition':f'attachment; filename="{identity}.zip"','Cache-Control':'no-store'})
        buffer.replace(target);return target

    def call(self,action,data):
        if action=='options':return self.options()
        if action=='generate':return self.generate(data)
        if action=='history':return self.history(data)
        if action=='results':return self.results(data)
        if action=='forget':return self.forget(data)
        if action=='resume':
            with self.context.jobs.lock,self.lock:self.enqueue(data.get('id'))
            return {'queued':True}
        if action=='cancel':
            with self.context.jobs.lock,self.lock:
                batch=self.batch(data.get('id'))
                if batch['status'] in ACTIVE and batch.get('job_id'):self.context.jobs.cancel(batch['job_id'])
            return {'cancelled':True}
        raise ValueError('Unbekannte Plugin-Aktion.')


def create(context):return Service(context)
