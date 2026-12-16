"""Optional per-conversation local instruction tools, independent of chat generation."""
import copy
import uuid
from types import SimpleNamespace

from app.model_tasks import ModelTasks, IMAGE_QUALITY
from app.chat_voice import settings as voice_settings
from app.chat_router import ChatRouter,router_settings


class ConversationRequests:
    def __init__(self, chat, models, prepare):
        self.chat,self.models=chat,models
        self.router=ChatRouter(models,prepare)
        self.tasks=ModelTasks(SimpleNamespace(id='chat',root=chat.directory.parent.parent,outputs=chat.directory,
            media_prefix='/api/media/Qwen/',models=models,prepare=prepare,temporary_media=chat.temporary_media))
        for identity,conversation in chat.conversations.items():
            requests=[r for m in conversation['messages'] for r in m.get('requests',[]) if r.get('url')]
            if requests:self.tasks.group_images('chat:'+identity,conversation['title'],requests)

    def profile(self, conversation):
        defaults=self.models.snapshot()['defaults']
        profile=copy.deepcopy(conversation.get('requests_profile',{
            'enabled':False,'instruct_model':defaults['orchestration'],'image_model':defaults['text_to_image']}))
        profile.setdefault('image_quality','standard')
        profile.setdefault('voice_enabled',False);profile.setdefault('voice_contact',None);profile.setdefault('voice_model',defaults.get('speech'))
        profile.setdefault('router_enabled',False);profile.setdefault('router_model','laya-colibri')
        return profile

    def configure(self, identity, data):
        with self.chat.jobs.lock,self.chat.lock:
            if self.chat.privacy:self.chat.privacy.require('chat:'+str(identity))
            conversation=self.chat.conversations.get(identity)
            if not conversation:raise ValueError('Gespräch nicht verfügbar.')
            if self.chat.jobs.state['active'] and self.chat.active_conversation==identity:
                raise ValueError('Bitte zuerst die laufende Antwort abschließen oder stoppen.')
            profile={'enabled':data.get('enabled') is True,'instruct_model':data.get('instruct_model'),
                'image_model':data.get('image_model'),'image_quality':data.get('image_quality','standard')}
            profile.update(voice_settings(data,self.models.snapshot()['defaults'],self.models))
            profile.update(router_settings(data,self.models))
            if profile['image_quality'] not in IMAGE_QUALITY:raise ValueError('Ungültige Bildqualität.')
            for key,role in [('instruct_model','chat'),('image_model','text_to_image')]:
                if not profile[key]:raise ValueError('Bitte ein lokales Modell wählen.')
                self.models.spec(role,profile[key])
                if (profile['enabled'] or (key=='instruct_model' and profile['voice_enabled'])) and not self.models.engine(role,profile[key]).installed():
                    raise ValueError('Bitte zuerst die gewählten Modelle installieren.')
            conversation['requests_profile']=profile;self.chat._changed(identity)
            return self.chat.snapshot(identity)

    def after_reply(self, identity, user, answer, job, routed_profile=None):
        with self.chat.lock:
            conversation=self.chat.conversations.get(identity)
            if not conversation or identity in self.chat.deleting:return
            profile=copy.deepcopy(routed_profile) if routed_profile is not None else self.profile(conversation)
        for enabled,planner in [(profile['enabled'],'plan_image'),(profile.get('voice_enabled'),'plan_voice')]:
            if not enabled:continue
            try:
                requests=getattr(self.tasks,planner)(profile['instruct_model'],user,answer['content'],job)
                if planner=='plan_voice' and answer.get('voice_only') and not requests:raise ValueError('Das Instruct-Modell hat keine Sprachnachricht vorbereitet. Bitte erneut versuchen.')
                for request in requests:self.enqueue(identity,answer,profile,request)
            except Exception as error:
                job.check()
                with self.chat.lock:
                    answer['request_error']=str(error)[:200];self.chat._changed(identity)

    def enqueue(self, identity, answer, profile, request):
        with self.chat.jobs.lock:
            return self._enqueue_locked(identity,answer,profile,request)

    def _enqueue_locked(self, identity, answer, profile, request):
        profile=copy.deepcopy(profile);request=copy.deepcopy(request);voice=request.get('type')=='voice'
        token=uuid.uuid4().hex
        item=dict(request,id=token,status='queued')
        with self.chat.lock:
            if identity not in self.chat.conversations or identity in self.chat.deleting:return
            answer.setdefault('requests',[]).append(item);self.chat._changed(identity)
        def cancelled():
            with self.chat.lock:item['status']='cancelled';self.chat._changed(identity)
        def work(job):
            try:
                with self.chat.lock:
                    if identity not in self.chat.conversations:return
                    item['status']='running';self.chat._changed(identity)
                group=('chat:'+identity,self.chat.conversations[identity]['title'])
                temporary=bool(self.chat.conversations[identity].get('temporary'))
                options={'temporary':True} if temporary else {}
                if temporary:job.temporary=True
                if voice:result=self.tasks.voice(profile['voice_model'],profile['voice_contact'],request,job,token,group=group,**options)
                else:result=self.tasks.image(profile['image_model'],request['prompt'],job,token,
                    group=group,quality=profile.get('image_quality','standard'),**options)
                with self.chat.lock:item.update(result,status='complete');self.chat._changed(identity)
            except Exception as error:
                with self.chat.lock:
                    item.update(status='cancelled' if job.cancelled.is_set() else 'failed',error=str(error)[:200])
                    self.chat._changed(identity)
                raise
        try:
            title='[Temporärer Chat]' if self.chat.conversations[identity].get('temporary') else 'Geschützter Chat' if self.chat.privacy and self.chat.privacy.protected('chat:'+identity) else self.chat.conversations[identity]['title']
            result=self.chat.jobs.submit('Chat · Sprachnachricht' if voice else 'Chat · Bild',title,0,work,lambda:None,kind='audio' if voice else 'image',on_cancel=cancelled)
            with self.chat.lock:item['job_id']=result.get('submission',result)['id'];self.chat._changed(identity)
            if self.chat.privacy:self.chat.privacy.register_job(item['job_id'],'chat:'+identity)
        except Exception as error:
            with self.chat.lock:item.update(status='failed',error=str(error)[:200]);self.chat._changed(identity)
