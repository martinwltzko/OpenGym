"""Server-owned conversations: browser disconnects never own inference or history."""
import copy
import json
import logging
import threading
import time
import uuid
from pathlib import Path

from llm_engine import LlmEngine, MODEL_NAME, ROOT
from app.chat_store import ChatStore
from app.chat_voice import dialogue_content,asks_for_voice
from app.chat_router import release_engines

SYSTEM = (f"You are {MODEL_NAME}, the local chat assistant in OpenGym. Reply in the user's language. "
          "OpenGym offers MOSS image generation, Qwen image editing, and a shared image gallery in other tabs. "
          "You can help with text, code and image prompts; you have no tools or direct file access.")


class ChatService:
    def __init__(self, jobs, release_images, root=ROOT, engine=None, engine_factory=None, prepare_engine=None,privacy=None):
        self.jobs, self.release_images = jobs, release_images
        self.root = Path(root)
        self.directory = (self.root.parents[1] if self.root == ROOT else self.root) / "outputs" / "Qwen"
        self.directory.mkdir(parents=True, exist_ok=True)
        self.index_file = self.root / "cache" / "chat-index.json"
        self.index_file.parent.mkdir(parents=True, exist_ok=True)
        self.engine = engine or LlmEngine()
        self.engine_factory, self.prepare_engine = engine_factory, prepare_engine
        self.lock = threading.RLock()
        self.revision = uuid.uuid4().hex
        self.last_save = 0.0
        database = (self.root.parents[1] / "data" if self.root == ROOT else self.root) / "opengym.sqlite3"
        self.privacy=privacy
        self.store = ChatStore(database,privacy=privacy)
        self.conversations = self.store.load()
        self.current = self.store.preference("current")
        self.active_conversation = None
        self.active_job = None
        self.deleting = set()
        self.on_reply = None
        self.requests = None
        from app.temporary_media import TemporaryMedia
        self.temporary_media = TemporaryMedia()
        deleted = self.store.deleted()
        for path in self.directory.glob("*.meta"):
            try:
                if privacy and privacy.scope_for(path):continue
                conversation = json.loads(path.read_text(encoding="utf-8"))
                if conversation["id"] != path.stem or path.stem in deleted or conversation.get("temporary"):
                    continue
                if conversation["id"] not in self.conversations:
                    self.conversations[conversation["id"]] = conversation
                    self.store.save(conversation)
            except (OSError, ValueError, KeyError, TypeError):
                continue
        try:
            if not self.current:
                self.current = json.loads(self.index_file.read_text(encoding="utf-8"))["current"]
        except (OSError, ValueError, KeyError):
            pass
        if self.current not in self.conversations:
            if self.conversations:
                self.current = max(self.conversations, key=lambda key: self.conversations[key]["updated_at"])
            else:
                self._new()
        for conversation in self.conversations.values():
            interrupted = False
            for message in conversation["messages"]:
                if message.get("status") in ("loading", "streaming"):
                    message["status"] = "interrupted"
                    interrupted = True
                for request in message.get('requests',[]):
                    if request['status'] in ('queued','running'):
                        request.update(status='interrupted',error='OpenGym wurde beendet.')
                        interrupted=True
            if interrupted:
                self._save(conversation["id"])

    @staticmethod
    def _atomic(path, data):
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        for attempt in range(4):
            try:
                temporary.replace(path)
                return
            except PermissionError:
                if attempt == 3:
                    raise
                time.sleep(0.025 * (attempt+1))

    def _save(self, conversation_id=None):
        conversation_id = conversation_id or self.current
        if conversation_id in self.deleting:return
        conversation = self.conversations[conversation_id]
        if conversation.get('_private_locked'):return
        if conversation.get("temporary"):
            return
        self.store.save(conversation)
        scope='chat:'+conversation_id
        private=bool(self.privacy and self.privacy.protected(scope))
        if private:self.privacy.write(self.directory/f'{conversation_id}.meta',scope,json.dumps(conversation,ensure_ascii=False).encode(),'application/json')
        else:self._atomic(self.directory / f"{conversation_id}.meta", conversation)
        parts = [f"# {conversation['title']}\n\nModel: {conversation['model']}\n"]
        for message in conversation["messages"]:
            if message["content"]:
                speaker = 'You' if message['role'] == 'user' else message.get('model', conversation['model'])
                parts.append(f"\n## {speaker}\n\n{message['content']}\n")
                if message.get("status") in ("cancelled", "interrupted"):
                    parts.append("\n*Reply stopped.*\n")
        document = self.directory / f"{conversation_id}.md"
        if private:self.privacy.write(document,scope,''.join(parts).encode('utf-8'),'text/markdown')
        else:
            temporary = document.with_suffix(".md.tmp")
            temporary.write_text("".join(parts), encoding="utf-8")
            temporary.replace(document)
        self._remember_current()
        self.last_save = time.monotonic()

    def _remember_current(self):
        saved = [c for c in self.conversations.values() if not c.get("temporary")]
        identity = self.current if any(c["id"] == self.current for c in saved) else (
            max(saved, key=lambda c: c["updated_at"])["id"] if saved else "")
        self._atomic(self.index_file, {"current": identity})
        self.store.preference("current", identity)

    def _changed(self, conversation_id=None, save=True):
        conversation_id = conversation_id or self.current
        if conversation_id not in self.conversations or conversation_id in self.deleting:
            return  # A cancelled reply cannot recreate a chat deleted from another device.
        self.revision = uuid.uuid4().hex
        self.conversations[conversation_id]["updated_at"] = time.time()
        if save:
            self._save(conversation_id)

    def _new(self, temporary=False):
        with self.lock:
            self.current = uuid.uuid4().hex
            self.conversations[self.current] = {"schema": "opengym.chat.v1", "id": self.current, "title": "New conversation",
                "created_at": time.time(), "updated_at": time.time(), "model": getattr(self.engine, "model_name", MODEL_NAME),
                "temporary": bool(temporary), "messages": []}
            self._changed()
            return self.snapshot()

    def new(self, temporary=False):
        return self._new(temporary)

    def delete(self, conversation_id):
        scope='chat:'+str(conversation_id)
        if self.privacy and self.privacy.protected(scope) and hasattr(self.privacy,'delete_handler'):
            self.privacy.delete_handler(scope)
            return self.snapshot()
        from app.chat_assets import ChatAssets, cancel_chat_jobs, wait_for_chat_jobs
        # Admission lock first, matching send(); deletion works while any other job runs.
        with self.jobs.lock, self.lock:
            if self.privacy:self.privacy.require('chat:'+str(conversation_id))
            if conversation_id not in self.conversations:
                raise ValueError("Dieses Gespräch wurde bereits gelöscht.")
            if conversation_id in self.deleting:raise ValueError('Dieses Gespräch wird bereits gelöscht.')
            self.deleting.add(conversation_id)
            conversation = self.conversations[conversation_id]
            job_ids={r.get('job_id') for m in conversation['messages'] for r in m.get('requests',[])}
            if self.active_conversation==conversation_id:job_ids.add(self.active_job)
            worker=cancel_chat_jobs(self.jobs,job_ids)
        try:
            wait_for_chat_jobs(worker)
            with self.jobs.lock,self.lock:
                project=self.root.parents[1] if self.root==ROOT else self.root
                if conversation.get('temporary'):
                    self.temporary_media.remove(conversation_id)
                else:
                    ChatAssets(project,self.directory,'chat:'+conversation_id).delete(conversation,self.jobs,job_ids)
                result=self._delete_stopped(conversation_id)
                if self.privacy:self.privacy.forget('chat:'+conversation_id)
                return result
        finally:
            with self.lock:self.deleting.discard(conversation_id)

    def _delete_stopped(self, conversation_id):
        conversation=self.conversations[conversation_id]
        if not conversation.get("temporary"):
            self.store.delete(conversation_id)
            for suffix in (".md", ".meta", ".tmp", ".md.tmp"):
                (self.directory / (conversation_id + suffix)).unlink(missing_ok=True)
        del self.conversations[conversation_id]
        if self.active_conversation == conversation_id:
            self.active_conversation = None
            if self.jobs.state.get('id') == self.active_job:
                self.jobs.state["prompt"] = "[Gelöschtes Gespräch]"
                self.jobs._save()
            self.active_job = None
        if self.current == conversation_id:
            self.current = max(self.conversations, key=lambda k: self.conversations[k]["updated_at"]) if self.conversations else None
        if not self.conversations:
            self._new()
        self._remember_current()
        self.revision = uuid.uuid4().hex
        return self.snapshot()

    def select(self, conversation_id):
        with self.lock:
            if self.privacy:self.privacy.require('chat:'+str(conversation_id))
            if conversation_id not in self.conversations:
                raise ValueError("This conversation is unavailable. Refresh the page.")
            self.current = conversation_id
            if not self.conversations[conversation_id].get("temporary"):
                self._remember_current()
            self.revision = uuid.uuid4().hex
            return self.snapshot(conversation_id)

    def snapshot(self, conversation_id=None):
        from app.models.context import context_limits
        with self.lock:
            conversation_id = conversation_id if conversation_id in self.conversations else self.current
            conversation = self.conversations[conversation_id]
            ordered = sorted(self.conversations.values(), key=lambda item: item["updated_at"], reverse=True)
            def locked(item):return bool(self.privacy and not self.privacy.allowed('chat:'+item['id']))
            label=lambda item:self.privacy.label('chat:'+item['id']) if self.privacy else {}
            choices = [(label(item).get('public_name') or 'Geschützter Chat' if locked(item) else item['title'],item['id']) for item in ordered]
            conversations = [{"id": item["id"], "title": (label(item).get('public_name') or 'Geschützter Chat') if locked(item) else item["title"], "updated_at": item["updated_at"],
                "preview": next((m["content"][:140] for m in reversed(item["messages"]) if m["content"]), "Noch keine Nachrichten"),
                "messages": len(item["messages"]), "temporary": item.get("temporary", False),
                "voice_contact":None if locked(item) else item.get('requests_profile',{}).get('voice_contact'),
                "private":bool(self.privacy and self.privacy.protected('chat:'+item['id'])),"locked":locked(item),**label(item)} for item in ordered]
            for item in conversations:
                if item['locked']:item.update(preview='Mit PIN entsperren',messages=0)
            messages = []
            is_locked=locked(conversation)
            for message in ([] if is_locked else conversation["messages"]):
                content = message["content"]
                if message["role"] == "assistant":
                    status = message.get("status")
                    if not content:
                        content = {"loading": "Loading the model…", "streaming": "Writing…", "failed": "Reply failed. You can send another message.",
                                   "cancelled": "Reply stopped.", "interrupted": "Reply interrupted when OpenGym closed."}.get(status, "")
                    elif status in ("cancelled", "interrupted"):
                        content += "\n\n*Reply stopped.*"
                if content or message.get("voice_only") or message.get("requests"):
                    messages.append({"role": message["role"], "content": content,
                        'requests':copy.deepcopy(message.get('requests',[])),'request_error':message.get('request_error') or (content if message.get('voice_only') and message.get('status') in ('failed','cancelled','interrupted') else ''),'routing':copy.deepcopy(message.get('routing',{})),
                        'voice_only':bool(message.get('voice_only') or any(r.get('type')=='voice' for r in message.get('requests',[])))})
            last = next((message for message in reversed(conversation["messages"]) if message["role"] == "assistant"), {})
            metrics = {} if is_locked else last.get("metrics", {})
            temporary = conversation.get("temporary", False)
            detail = "Temporär · nur im Arbeitsspeicher, bis OpenGym beendet wird." if temporary else "Auf diesem PC gespeichert."
            if metrics.get("tokens_per_second"):
                detail = f"{metrics['tokens']} tokens · {metrics['tokens_per_second']:.1f} tokens/s · {metrics['seconds']:.1f}s" + (" · temporär" if temporary else "")
            return {"revision": self.revision+":"+conversation_id+(':locked' if is_locked else ''), "current": conversation_id, "active_conversation": self.active_conversation,
                    "conversation_revision": f"{conversation_id}:{conversation['updated_at']}:{0 if is_locked else len(conversation['messages'])}:{is_locked}",
                    "choices": choices, "conversations": conversations,
                    "messages": copy.deepcopy(messages), "detail": detail, "temporary": temporary, "installed": self.engine.installed(),
                    "export_file": str(self.directory / f"{conversation_id}.md") if conversation["messages"] and not temporary and not is_locked else None,
                    "download_status": self.engine.download_status() if hasattr(self.engine, "download_status") else "",
                    "requests_profile":self.requests.profile(conversation) if self.requests and not is_locked else None,
                    "private":bool(self.privacy and self.privacy.protected('chat:'+conversation_id)),"locked":is_locked,
                    **context_limits(self.engine)}

    def resolve_engine(self, model=None):
        return self.engine_factory(model) if self.engine_factory else self.engine

    def send(self, text, conversation_id, max_tokens=1024, temperature=0.7, model=None):
        engine = self.resolve_engine(model)
        used_engines=[engine]
        text = str(text or "").strip()
        if not text:
            raise ValueError("Write a message first.")
        if len(text) > 60000:
            raise ValueError("Please keep a message below 60,000 characters.")
        max_tokens, temperature = int(max_tokens), float(temperature)
        if max_tokens not in (512, 1024, 2048, 4096) or not 0 <= temperature <= 1.5:
            raise ValueError("Invalid response settings.")
        if not engine.installed():
            raise ValueError("The chat model is still downloading. Please wait for installation to finish.")

        def admitted():
            with self.lock:
                if self.privacy:self.privacy.require('chat:'+str(conversation_id))
                if conversation_id not in self.conversations:
                    raise ValueError("This conversation is unavailable. Refresh the page.")
                if conversation_id in self.deleting:raise ValueError('Dieses Gespräch wird gerade gelöscht.')
                self.active_conversation = conversation_id

            def work(context):
                context.check()
                with self.lock:
                    conversation = self.conversations[conversation_id]
                    conversation['model'] = getattr(engine, 'model_name', MODEL_NAME)
                    if not conversation["messages"]:
                        conversation["title"] = text[:55] + ("…" if len(text) > 55 else "")
                    conversation["messages"].append({"role": "user", "content": text})
                    system=SYSTEM.replace(MODEL_NAME, getattr(engine, "model_name", MODEL_NAME))
                    if self.requests and self.requests.profile(conversation)['enabled']:
                        system=(f"You are {getattr(engine,'model_name',MODEL_NAME)}, the local assistant in OpenGym. Reply in the user's language. "
                            "OpenGym CAN generate images locally with the selected image model. A separate image planner executes "
                            "the user's explicit picture requests automatically after your reply and shows the image in this conversation. "
                            "Images appear as independent messages. Only add meaningful companion text when useful; avoid generation acknowledgements. Do not say you cannot create or show images, "
                            "and do not offer a text description instead. The picture will appear once generation finishes. "
                            "Do not print tool calls or claim the image has already finished. You have no shell or file access.")
                    if self.requests and self.requests.profile(conversation).get('voice_enabled'):
                        system+=(" OpenGym CAN send local voice notes with Qwen TTS and the user's selected speaker. "
                            "A separate planner creates audio after your reply, only when the user explicitly requests a voice note or reading aloud. "
                            "Voice notes must be brief and natural, at most 30 seconds. Follow a requested delivery or choose a suitable natural tone yourself. Briefly acknowledge the request; "
                            "do not claim you cannot speak, print tool calls or claim the audio is already finished.")
                    history = [{'role': "system", "content": system}] + [
                        {"role": m["role"], "content": dialogue_content(m)} for m in conversation["messages"] if dialogue_content(m)]
                    answer = {"role": "assistant", "content": "", "status": "loading", "metrics": {},
                              "job_id":context.job_id,"voice_only":bool(self.requests and self.requests.profile(conversation).get("voice_enabled") and asks_for_voice(text)),
                              "model": getattr(engine, "model_name", MODEL_NAME), "provider": model,
                              "settings": {"max_tokens": max_tokens, "temperature": temperature}}
                    conversation["messages"].append(answer)
                    self._changed(conversation_id)

                def update(content, metrics):
                    context.check()
                    with self.lock:
                        answer.update(content=content, status=metrics["status"])
                        if metrics["status"] == "complete":
                            answer["metrics"] = metrics
                        self._changed(conversation_id, save=metrics["status"] == "complete" or time.monotonic()-self.last_save >= 1)

                try:
                    context.report(0, desc="Releasing image models from memory…")
                    reply_engine=engine;routed_profile=None
                    if self.requests:
                        profile=self.requests.profile(conversation)
                        if profile.get('router_enabled'):
                            route=self.requests.router.select(text,profile,model or self.requests.models.spec('chat')['id'],context)
                            reply_engine=self.resolve_engine(route['chat_model']);used_engines.append(reply_engine);routed_profile=route['profile']
                            history[0]['content']=history[0]['content'].replace(getattr(engine,'model_name',MODEL_NAME),getattr(reply_engine,'model_name',MODEL_NAME))
                            with self.lock:
                                answer.update(model=getattr(reply_engine,'model_name',MODEL_NAME),provider=route['chat_model'],routing=route['choices'])
                    if self.prepare_engine:self.prepare_engine(reply_engine)
                    else:self.release_images()
                    context.check()
                    reply_engine.generate(history, max_tokens, temperature, context, update)
                    if self.requests:self.requests.after_reply(conversation_id,text,answer,context,routed_profile)
                    if self.on_reply:
                        try:
                            self.on_reply(conversation_id)
                        except Exception:
                            logging.exception('Could not schedule a conversation title')
                except BaseException as exc:
                    with self.lock:
                        answer["status"] = "cancelled" if context.cancelled.is_set() else "failed"
                        answer["error"] = str(exc)
                        self._changed(conversation_id)
                    raise

            prompt = "[Temporärer Chat]" if self.conversations[conversation_id].get("temporary") else 'Geschützter Chat' if self.privacy and self.privacy.protected('chat:'+conversation_id) else text
            cleanup = lambda:release_engines(used_engines)
            result=self.jobs.start(getattr(engine, "model_name", MODEL_NAME), prompt, 0, work, cleanup, kind="chat")
            self.active_job=result['id']
            if self.privacy:self.privacy.register_job(result['id'],'chat:'+conversation_id)
            return result
        return self.jobs.when_idle(admitted)
