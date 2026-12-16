"""JSON API for the social interface, in the single model-owning backend process."""
import json
import re
import secrets
import shutil
import subprocess
import time
import uuid
import wave
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Body, Depends, File, HTTPException, UploadFile,Request,Response
from fastapi.responses import FileResponse, PlainTextResponse
from gradio import Error as GradioError
from starlette.concurrency import run_in_threadpool

from app.paths import MOSS as ROOT
OUTPUTS = ROOT.parents[1] / "outputs"
MODELS = {"MOSS", "Qwen-Image", "Qwen", "TTS", "Stable-Audio", "ACE-Step"}
SPEAKERS = ("Ryan", "Vivian", "Serena", "Aiden", "Eric", "Dylan", "Uncle_Fu", "Ono_Anna", "Sohee")
VOICES = ROOT.parents[1] / "inference/TTS" / "voices"


def voice_profile(identity):
    if not isinstance(identity, str) or len(identity) != 32 or not identity.isalnum():
        raise ValueError("Wähle ein gespeichertes Stimmenprofil.")
    return json.loads((VOICES / (identity+".meta")).read_text(encoding="utf-8"))


def output_path(model, name):
    if model not in MODELS or Path(name).name != name or name in (".", ".."):
        raise HTTPException(404, "File unavailable")
    path = (OUTPUTS / model / name).resolve()
    if path.parent != (OUTPUTS / model).resolve() or path.suffix not in (".png", ".meta", ".md", ".wav") or not path.is_file():
        raise HTTPException(404, "File unavailable")
    return path


def media_url(path):
    path = Path(path)
    if path.parent==OUTPUTS/'privacy-covers':return '/api/privacy/covers/'+quote(path.name)
    from app.privacy import get_vault
    scope=get_vault(OUTPUTS.parent).scope_for(path)
    suffix='?private='+quote(scope) if scope else ''
    if path.parent.parent==OUTPUTS/'plugins':
        return f'/api/media/plugins/{quote(path.parent.name)}/{quote(path.name)}'+suffix
    return f"/api/media/{quote(path.parent.name)}/{quote(path.name)}"+suffix


def source_path(token):
    # Browser tokens identify saved originals or normalized uploads, never arbitrary disk paths.
    if token.startswith("output:"):
        _, model, name = token.split(":", 2)
        path = output_path(model, name)
        if model == "Qwen" or path.suffix != ".png":
            raise ValueError("Choose a saved image.")
        from app.privacy import get_vault
        if get_vault(OUTPUTS.parent).scope_for(path):
            raise ValueError('Geschützte Bilder bitte zuerst bewusst exportieren und anschließend als Referenz hochladen. Die Bearbeitung erstellt eine neue, ungeschützte Ausgabe.')
        return str(path)
    if token.startswith("upload:"):
        name = token[7:]
        if Path(name).name == name and name.endswith(".png"):
            path = ROOT.parents[1] / "inference/Qwen-Image" / "cache" / "image-previews" / name
            if path.is_file():
                return str(path)
    raise ValueError("Upload or select an image first.")


def router(studio):
    from app.privacy import get_vault
    from app.privacy.vault import viewer,Locked
    vault=get_vault(ROOT.parents[1])
    async def private_context(request:Request,response:Response):
        session=request.cookies.get('opengym_private_client','')
        if not re.fullmatch('[a-f0-9]{64}',session):
            session=secrets.token_hex(32)
            response.set_cookie('opengym_private_client',session,httponly=True,samesite='strict',
                secure=request.headers.get('x-forwarded-proto',request.url.scheme)=='https',path='/')
        token=viewer.set(session)
        try:yield
        finally:viewer.reset(token)
    api = APIRouter(prefix="/opengym",dependencies=[Depends(private_context)])

    def secure_file(path,**options):
        scope=vault.scope_for(path)
        if scope:
            try:vault.require(scope)
            except Locked:raise HTTPException(423,'Dieses Gespräch ist gesperrt. Bitte den PIN eingeben.')
            vault.encrypt_file(path,scope)  # fail closed if a previous migration was interrupted
            headers=options.pop('headers',{})
            headers.update({'Cache-Control':'no-store','X-OpenGym-Encrypted':'1','X-OpenGym-Scope':scope,'X-Content-Type-Options':'nosniff'})
            options.pop('media_type',None)
            return FileResponse(path,media_type='application/octet-stream',headers=headers,**options)
        return FileResponse(path,**options)

    def require_asset(asset):
        if not isinstance(asset,str):return
        path=(OUTPUTS/asset).resolve()
        if not path.is_relative_to(OUTPUTS.resolve()):raise ValueError('Medium nicht verfügbar.')
        scope=vault.scope_for(path)
        if scope:vault.require(scope)

    def require_group(identity):
        if not identity:return
        vault.require('space:'+identity)
        with groups.store.connect() as db:assets=[row[0] for row in db.execute('SELECT image FROM gallery_members WHERE group_id=?',(identity,))]
        for asset in assets:require_asset(asset)
    from app.resources import ResourceMonitor
    from app.energy import EnergyStore
    energy = EnergyStore(ROOT.parents[1] / 'data' / 'energy.sqlite3')
    studio.jobs.energy = energy
    monitor = ResourceMonitor(energy)
    from app.gallery_groups import GalleryGroups
    groups = GalleryGroups(ROOT.parents[1] / 'data' / 'opengym.sqlite3')
    from app.thumbnails import ThumbnailService, ThumbnailStore
    thumbnails = ThumbnailService(studio, ThumbnailStore(ROOT.parents[1] / 'data' / 'opengym.sqlite3', OUTPUTS))
    from app.voice_previews import VoicePreviews
    voice_previews = VoicePreviews(studio)

    def invoke(action):
        try:
            return action()
        except HTTPException:
            raise
        except Locked as exc:raise HTTPException(423,str(exc)) from exc
        except (ValueError, RuntimeError, KeyError, TypeError, OSError, GradioError) as exc:
            raise HTTPException(400, str(exc).strip("'")) from exc

    @api.get("/state")
    def state(conversation: str | None = None):
        job = vault.filter_job(studio.jobs.snapshot())
        preview = job.get("preview")
        if preview:
            preview["url"] = "/api/preview?v=" + quote(preview["revision"])
            scope=vault.job_scope(job.get('id'))
            if scope:preview['url']+='&private='+quote(scope)
            preview.pop("image_path", None)
        # All durable outputs are presented through narrow, model-scoped media routes.
        for saved in job["results"].values():
            saved["images"] = [media_url(p) for p in saved["images"]]
            saved["files"] = [media_url(p) for p in saved["files"]]
        from app.privacy.media import tag_media_urls
        chat = tag_media_urls(studio.chat.snapshot(conversation),vault)
        if chat["export_file"]:
            chat["export_file"] = media_url(chat["export_file"])
        return {"job": job, "chat": chat, "model_label": studio.chat.engine.model_label,
                "model": studio.chat.engine.model_name, "idle_release_seconds": 60, "server_time": time.time(),
                "resources": monitor.snapshot(),
                "orchestration": studio.orchestration.snapshot() if hasattr(studio, 'orchestration') else None}

    @api.get("/models")
    def models():
        return studio.models.snapshot()

    @api.get("/settings")
    def settings():
        return studio.settings.snapshot()

    @api.post('/privacy/session/reset')
    def private_reset():
        session=viewer.get()
        with vault.lock:
            for pair in list(vault.grants):
                if pair[0]==session:vault.grants.pop(pair)
        return {'locked':True}

    @api.get('/privacy')
    def private_index():return studio.privacy.index()

    @api.get('/privacy/chat')
    def private_chat(scope:str):return invoke(lambda:studio.privacy.public(scope))

    @api.post('/privacy/protect')
    def private_protect(data:dict=Body(...)):
        return invoke(lambda:studio.privacy.protect(data.get('scope'),data.get('config'),data.get('key'),data.get('presentation')))

    @api.post('/privacy/presentation')
    def private_presentation(data:dict=Body(...)):
        return invoke(lambda:studio.privacy.presentation(data.get('scope'),data.get('presentation')))

    @api.post('/privacy/failure')
    def private_failure(data:dict=Body(...)):
        return invoke(lambda:studio.privacy.failure(data.get('scope')))

    @api.post('/privacy/delete')
    def private_delete(data:dict=Body(...)):
        return invoke(lambda:studio.privacy.delete(data.get('scope')))

    @api.get('/privacy/covers/{name}')
    def private_cover(name:str):
        path=invoke(lambda:studio.privacy.management.cover_file(name))
        return FileResponse(path,media_type='image/webp',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

    @api.post('/privacy/unlock')
    def private_unlock(data:dict=Body(...)):
        return invoke(lambda:studio.privacy.unlock(data.get('scope'),data.get('key')))

    @api.post('/privacy/lock')
    def private_lock(data:dict=Body(...)):return invoke(lambda:studio.privacy.lock(data.get('scope')))

    @api.post('/privacy/unprotect')
    def private_unprotect(data:dict=Body(...)):return invoke(lambda:studio.privacy.unprotect(data.get('scope')))

    @api.get('/energy')
    def energy_status():
        return energy.snapshot()

    @api.post('/energy/settings')
    def energy_settings(data: dict = Body(...)):
        return invoke(lambda: energy.update_settings(data))

    @api.post("/settings/plugins/toggle")
    def plugin_toggle(data: dict = Body(...)):
        return invoke(lambda: studio.jobs.when_idle(lambda: studio.plugins.toggle(data.get('id'),data.get('enabled') is True)))

    @api.get("/plugins/{identity}/asset/{name}")
    def plugin_asset(identity: str, name: str):
        path=invoke(lambda: studio.plugins.asset(identity,name))
        return FileResponse(path,media_type='application/javascript' if name.endswith('.js') else 'text/css',headers={'Cache-Control':'no-store'})

    @api.post("/plugins/{identity}/upload")
    async def plugin_upload(identity: str, file: UploadFile = File(...)):
        raw=await file.read(10*1024*1024+1);name=file.filename or 'export.xml';await file.close()
        if len(raw)>10*1024*1024: raise HTTPException(400,'Datei ist größer als 10 MB.')
        return await run_in_threadpool(lambda: invoke(lambda: studio.plugins.active(identity)['service'].upload(name,raw)))

    @api.get("/plugins/{identity}/download/{token}")
    def plugin_download(identity: str, token: str):
        path=invoke(lambda: studio.plugins.active(identity)['service'].download(token))
        if isinstance(path,Response):return path
        return secure_file(path,filename=path.name)

    @api.post("/plugins/{identity}/{action}")
    def plugin_action(identity: str, action: str, data: dict = Body(default={})):
        from app.privacy.media import tag_media_urls
        return invoke(lambda: tag_media_urls(studio.plugins.active(identity)['service'].call(action,data),vault))

    @api.post("/settings/credential")
    def settings_credential(data: dict = Body(...)):
        if data.get("id") != "huggingface":
            raise HTTPException(400, "Nur der Hugging-Face-Zugang für lokale Modelldownloads wird unterstützt.")
        return invoke(lambda: studio.settings.credentials.save("huggingface",data.get("value"),"Hugging Face"))

    @api.post("/settings/models/add")
    def settings_model_add(data: dict = Body(...)):
        return invoke(lambda: studio.jobs.when_idle(lambda: studio.settings.add_local(data)))

    @api.get("/settings/browse")
    def settings_browse(path: str = ""):
        return invoke(lambda: studio.settings.browse(path))

    @api.post("/settings/models/remove")
    def settings_model_remove(data: dict = Body(...)):
        return invoke(lambda: studio.jobs.when_idle(lambda: studio.models.remove(data["id"])))

    @api.post("/settings/install")
    def settings_install(data: dict = Body(...)):
        return invoke(lambda: studio.settings.install(data["id"]))

    @api.post("/settings/uncensored")
    def settings_uncensored(data: dict = Body(...)):
        return invoke(lambda: studio.jobs.when_idle(lambda: studio.settings.show_uncensored(data.get("enabled") is True, data.get("accepted") is True)))

    @api.post('/models/colibri/test')
    def colibri_test(data: dict = Body(...)):
        return invoke(lambda: studio.settings.colibri.submit(data['id']))

    @api.post("/settings/tailscale")
    def settings_tailscale(data: dict = Body(...)):
        return invoke(lambda: studio.settings.tailscale(data.get("enabled") is True))

    @api.post("/models/reload")
    def models_reload():
        return invoke(lambda: studio.jobs.when_idle(studio.models.reload))

    @api.post("/models/select")
    def models_select(data: dict = Body(...)):
        return invoke(lambda: studio.jobs.when_idle(lambda: studio.models.select(data["role"], data["model"])))

    @api.get("/audio/models")
    def audio_models():
        return studio.audio.models()

    @api.post("/audio/generate")
    def audio_generate(data: dict = Body(...)):
        return invoke(lambda: studio.audio.submit(data))

    @api.get("/audio/clips")
    def audio_clips():
        clips = studio.audio.clips()
        for clip in clips:
            clip["url"] = media_url(clip.pop("file"))
            clip["meta_url"] = media_url(clip.pop("meta"))
        return {"clips": clips}

    def gallery_library(model="all", group=None):
        from app.gallery import scan
        records = scan()
        folders = [studio.privacy.folders.decorate(folder) for folder in groups.snapshot()]
        hidden={asset for folder in folders if folder.get('locked') for asset in folder['images']}
        records=[row for row in records if row[0].parent.name+'/'+row[0].name not in hidden and (not vault.scope_for(row[0]) or vault.allowed(vault.scope_for(row[0])))]
        if model in ("MOSS", "Qwen Image"):
            records = [record for record in records if record[1] == model]
        visible_ids={path.parent.name+'/'+path.name for path,_,_,_ in records}
        for folder in folders:folder['images']=[image for image in folder['images'] if image in visible_ids]
        folders=[folder for folder in folders if folder['images'] or (folder.get('private') and folder.get('kind','images')=='images')]
        membership = {image: folder["id"] for folder in folders for image in folder["images"]}
        active = next((folder for folder in folders if folder["id"] == group), None)
        if active and active.get('locked'):raise Locked()
        # A group dissolved on another device returns its viewer to the total view.
        group = active["id"] if active else None
        visible = [r for r in records if (membership.get(r[0].parent.name+"/"+r[0].name) == group
            if group else r[0].parent.name+"/"+r[0].name not in membership)]
        items = []
        for path, label, stamp, size in visible:
            try:
                metadata = vault.json(path.with_suffix('.meta'))
                parameters = metadata.get("parameters", {})
                parameters = parameters.get("parameters", parameters)
            except (OSError, ValueError, AttributeError):
                parameters = {}
            items.append({"id": f"{path.parent.name}/{path.name}", "model": label,
                "url": media_url(path), "meta_url": media_url(path.with_suffix(".meta")),
                "source": f"output:{path.parent.name}:{path.name}",
                "prompt": parameters.get("prompt", parameters.get("instruction", "")),
                "width": parameters.get("width"), "height": parameters.get("height"),
                "seed": parameters.get("seed"), "created_at": stamp/1e9, "bytes": size})
        if not group:
            by_id = {r[0].parent.name+"/"+r[0].name:r for r in records}
            for folder in folders:
                images = [by_id[i] for i in folder["images"] if i in by_id]
                if images or folder.get('private'):
                    items.append({"id": "group:"+folder["id"], "type": "group", "group_id": folder["id"],
                        "name": folder["name"], "count": len(images), "created_at": max(folder["created_at"], max((r[2]/1e9 for r in images),default=0)),
                        "private":folder.get('private',False),"locked":folder.get('locked',False),"public_name":folder.get('public_name'),"cover_url":folder.get('cover_url'),"privacy_scope":folder['privacy_scope'],"privacy_scopes":folder.get('privacy_scopes',[]),
                        "previews": [] if folder.get('locked') else [media_url(r[0]) for r in images[:4]]})
        thumbnails.decorate(items)
        items = groups.ordered(items, group)
        return items, records, folders, active

    @api.get("/gallery")
    def gallery(page: int = 1, model: str = "all", group: str | None = None):
        from app.gallery import PAGE_SIZE
        items, records, folders, active = invoke(lambda:gallery_library(model, group))
        total = len(items)
        pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        page = min(pages, max(1, page))
        return {"items": items[(page-1)*PAGE_SIZE:page*PAGE_SIZE], "page": page, "pages": pages, "total": total,
                "total_images": len(records), "group": {key:active.get(key) for key in ('id','name','private','locked','privacy_scope','privacy_scopes')} if active else None,
                "revision": str([(str(p), stamp, size) for p, _, stamp, size in records])+str(folders)+str([(item["id"],item.get("thumbnail")) for item in items])}

    @api.post('/thumbnails')
    def create_thumbnail(data: dict = Body(...)):
        invoke(lambda:require_asset(data.get('asset')))
        return invoke(lambda: thumbnails.create(data.get('asset'), data.get('model')))

    @api.get('/thumbnails/{token}')
    def get_thumbnail(token: str, download: bool = False):
        path, name = invoke(lambda: thumbnails.store.file(token))
        return secure_file(path, media_type='image/webp', filename=name if download else None,
                            headers={'Cache-Control':'private, max-age=31536000, immutable','X-Content-Type-Options':'nosniff'})

    @api.post("/gallery/order")
    def gallery_order(data: dict = Body(...)):
        def move():
            group = data.get("group")
            if group is not None and not isinstance(group, str):
                raise ValueError("Ungültige Bildreihenfolge.")
            items, _, _, active = gallery_library(group=group)
            if group and (not active or active["id"] != group):
                raise ValueError("Diese Gruppe wurde bereits aufgelöst.")
            target, position = data.get("target"), data.get("position", "before")
            if "direction" in data:
                direction = data["direction"]
                if type(direction) is not int or direction not in (-1, 1):
                    raise ValueError("Ungültige Bildreihenfolge.")
                visible, _, _, _ = gallery_library(data.get("model", "all"), group)
                ids = [item["id"] for item in visible]
                if data.get("item") not in ids:
                    raise ValueError("Das Bild oder die Gruppe ist nicht mehr verfügbar.")
                index = ids.index(data["item"]) + direction
                if not 0 <= index < len(ids):
                    return {"moved": False}
                target, position = ids[index], "before" if direction < 0 else "after"
            groups.move(items, data.get("item"), target, position, group)
            return {"moved": True}
        return invoke(move)

    @api.get("/spaces")
    def media_spaces(kind: str = "music", group: str | None = None, speaker: str | None = None):
        from app.spaces import snapshot
        def library():
            from app.voice_contacts import contacts
            speakers = contacts() if kind == 'speech' else []
            return snapshot(kind, group, studio.audio, groups, media_url, thumbnails=thumbnails, privacy=studio.privacy.folders,
                            contacts={contact['id']:contact for contact in speakers}, speaker=speaker)
        return invoke(library)

    @api.post("/gallery/group")
    def gallery_group(data: dict = Body(...)):
        invoke(lambda:(require_asset(data.get('image')),require_asset(data.get('target_image')),require_group(data.get('target_group'))))
        invoke(lambda:(studio.privacy.folders.mutable(asset=data.get('image')),studio.privacy.folders.mutable(asset=data.get('target_image')) if data.get('target_image') else None,studio.privacy.folders.mutable(identity=data.get('target_group')) if data.get('target_group') else None))
        return invoke(lambda: groups.combine(data.get("image"), data.get("target_image"), data.get("target_group")))

    @api.post("/gallery/group/rename")
    def gallery_group_rename(data: dict = Body(...)):
        invoke(lambda:require_group(data.get('id')))
        if vault.protected('space:'+str(data.get('id'))):
            invoke(lambda:studio.privacy.folders.rename(data.get('id'),data.get('name')))
            return {'renamed':True}
        with groups.store.connect() as db:
            members=[row[0] for row in db.execute('SELECT image FROM gallery_members WHERE group_id=?',(data.get('id'),))]
        if any(vault.scope_for(OUTPUTS/member) for member in members):
            raise HTTPException(400,'Gruppen geschützter Bilder behalten einen neutralen Namen. Den Chat kannst du über seinen Titel verwalten.')
        invoke(lambda: groups.rename(data.get("id"), data.get("name")))
        return {"renamed": True}

    @api.post("/gallery/group/dissolve")
    def gallery_group_dissolve(data: dict = Body(...)):
        invoke(lambda:require_group(data.get('id')))
        if vault.protected('space:'+str(data.get('id'))):
            invoke(lambda:studio.privacy.folders.unprotect('space:'+data['id']))
        invoke(lambda: groups.dissolve(data.get("id")))
        return {"dissolved": True}

    @api.post("/gallery/group/remove")
    def gallery_group_remove(data: dict = Body(...)):
        invoke(lambda:require_asset(data.get('image')))
        invoke(lambda:studio.privacy.folders.mutable(asset=data.get('image')))
        invoke(lambda: groups.remove(data.get("image")))
        return {"removed": True}

    @api.post("/gallery/delete")
    def gallery_delete(data: dict = Body(...)):
        invoke(lambda:require_asset(data.get('image')))
        invoke(lambda: groups.delete_image(data.get("image")))
        invoke(lambda: thumbnails.store.remove(data.get('image')))
        return {"deleted": True}

    @api.get('/media/plugins/{identity}/{name}')
    def plugin_media(identity: str, name: str, download: bool = False):
        if (not re.fullmatch(r'[a-z][a-z0-9-]{1,47}',identity) or Path(name).name!=name or '\\' in name
                or Path(name).suffix.lower() not in ('.wav','.meta','.zip','.png','.mp3','.csv','.json')):
            raise HTTPException(404,'Plugin export unavailable')
        folder=(OUTPUTS/'plugins'/identity).resolve();path=(folder/name).resolve()
        if path.parent!=folder or not path.is_file():raise HTTPException(404,'Plugin export unavailable')
        return secure_file(path,filename=name if download or path.suffix in ('.zip','.csv','.json','.meta') else None,
            headers={'X-Content-Type-Options':'nosniff'})

    @api.get("/media/{model}/{name}")
    def media(model: str, name: str, download: bool = False):
        path = output_path(model, name)
        return secure_file(path, filename=path.name if download else None,
                            headers={"X-Content-Type-Options": "nosniff"})

    @api.get("/preview")
    def preview(v: str | None = None):
        current = studio.jobs.preview_frame(v)
        if not current:
            raise HTTPException(404, "No active preview")
        scope=vault.job_scope(current.get('job_id'))
        if scope:invoke(lambda:vault.require(scope))
        path = Path(current["image_path"]).resolve()
        allowed = [ROOT / "cache" / "live-previews", ROOT.parents[1] / "inference/Qwen-Image" / "cache" / "live-previews"]
        if not any(path.is_relative_to(folder.resolve()) for folder in allowed) or not path.is_file():
            raise HTTPException(404, "Preview unavailable")
        if scope:
            import mimetypes
            from app.privacy.crypto import MAGIC
            raw=path.read_bytes()
            return Response(raw if raw.startswith(MAGIC) else vault.seal(scope,raw,mimetypes.guess_type(path.name)[0] or 'image/jpeg'),media_type='application/octet-stream',
                headers={'Cache-Control':'no-store','X-OpenGym-Encrypted':'1','X-OpenGym-Scope':scope})
        return FileResponse(path, headers={"Cache-Control": "no-store"})

    @api.get("/input/{name}")
    def input_preview(name: str):
        return FileResponse(invoke(lambda: source_path("upload:" + name)))

    @api.post("/upload")
    async def upload(files: list[UploadFile] = File(...)):
        from image_inputs import UPLOAD_EXTENSIONS, prepare_upload
        if not 1 <= len(files) <= 10:
            raise HTTPException(400, "Choose up to ten reference images.")
        output = []
        for file in files:
            extension = Path(file.filename or "").suffix.lower()
            if extension not in UPLOAD_EXTENSIONS:
                raise HTTPException(400, "Choose a PNG, JPEG, WebP, AVIF, GIF, BMP, TIFF or HEIC/HEIF image.")
            data = await file.read(40*1024*1024+1)
            if len(data) > 40*1024*1024:
                raise HTTPException(400, "Each image must be smaller than 40 MB.")
            temporary = ROOT.parents[1] / "inference/Qwen-Image" / "cache" / "uploads" / (uuid.uuid4().hex + extension)
            temporary.parent.mkdir(parents=True, exist_ok=True)
            try:
                temporary.write_bytes(data)
                path = Path(invoke(lambda: prepare_upload(str(temporary))))
                output.append({"source": "upload:"+path.name, "url": "/api/input/"+path.name,
                               "name": file.filename})
            finally:
                temporary.unlink(missing_ok=True)
                await file.close()
        return {"images": output}

    @api.post("/generate")
    def generate(data: dict = Body(...)):
        return invoke(lambda: studio.generate(data.get("prompt", ""), data.get("size", "Draft · 512"),
            data.get("ratio", "1:1"), data.get("steps", 50), data.get("cfg", 3), data.get("seed", 42),
            data.get("randomize", True), data.get("count", 1), data.get("negative", ""),
            "Automatic · recommended", enqueue=True, model=data.get("model")))

    @api.post("/edit")
    def edit(data: dict = Body(...)):
        def action():
            sources = data.get("images", [])
            if not 1 <= len(sources) <= 10:
                raise ValueError("Choose a main image and up to nine references.")
            paths = [source_path(token) for token in sources]
            return studio.editor.submit_edit(paths[0], data.get("prompt", ""), data.get("size", "Standard · 1024"),
                data.get("steps", 25), paths[1:], data.get("randomize", True), data.get("seed", 42),
                enqueue=True, model=data.get("model"))
        return invoke(action)

    @api.post("/cancel")
    def cancel(data: dict = Body(...)):
        if not isinstance(data.get("id"), str):
            raise HTTPException(400, "Choose the request to stop or remove.")
        return studio.jobs.cancel(data["id"])

    @api.post("/release")
    def release():
        return invoke(lambda: studio.jobs.release_now(lambda: studio.release_models(force=True)))

    @api.post("/queue/clear")
    def clear_finished_queue(data: dict = Body(...)):
        if not isinstance(data.get("id"), str):
            raise HTTPException(400, "Bitte den abgeschlossenen Auftrag auswählen.")
        return invoke(lambda: studio.jobs.clear_completed(data["id"]))

    @api.post("/chat/new")
    def chat_new(data: dict = Body(default={})):
        return invoke(lambda: studio.chat.new(temporary=data.get("temporary") is True))

    @api.post("/chat/delete")
    def chat_delete(data: dict = Body(...)):
        return invoke(lambda: studio.chat.delete(data["id"]))

    @api.post("/chat/select")
    def chat_select(data: dict = Body(...)):
        return invoke(lambda: studio.chat.select(data["id"]))

    @api.post("/chat/send")
    def chat_send(data: dict = Body(...)):
        return invoke(lambda: studio.chat.send(data.get("message", ""), data.get("conversation"),
                                               data.get("max_tokens", 1024), data.get("temperature", .7), model=data.get("model")))

    @api.get('/chat/temporary-media/{identity}/{name}')
    def temporary_chat_media(identity: str, name: str, download: bool = False):
        with studio.chat.lock:
            conversation=studio.chat.conversations.get(identity)
            if not conversation or not conversation.get('temporary'):
                raise HTTPException(404, 'Temporary media unavailable')
            try:raw,mime=studio.chat.temporary_media.get(identity,name)
            except KeyError:raise HTTPException(404, 'Temporary media unavailable') from None
        headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}
        if download:headers['Content-Disposition']='attachment; filename="'+name+'"'
        return Response(content=raw,media_type=mime,headers=headers)

    @api.post("/chat/requests")
    def chat_requests(data: dict = Body(...)):
        return invoke(lambda: studio.chat.requests.configure(data.get('conversation'),data))

    @api.get("/coding/state")
    def coding_state(project: str | None = None):
        return invoke(lambda: studio.coding.snapshot(project))

    @api.get("/coding/directories")
    def coding_directories(path: str | None = None, hidden: bool = False):
        from app.project_browser import directories
        return invoke(lambda: directories(path, hidden))

    @api.post("/coding/projects")
    def coding_project(data: dict = Body(...)):
        return invoke(lambda: studio.coding.register(data.get("name"), data.get("path")))

    @api.post("/coding/projects/delete")
    def coding_project_delete(data: dict = Body(...)):
        return invoke(lambda: studio.coding.delete(data.get("id")))

    @api.post("/coding/send")
    def coding_send(data: dict = Body(...)):
        return invoke(lambda: studio.coding.send(data.get("project"), data.get("message"),
                                               data.get("fresh") is True, model=data.get("model")))

    @api.get("/coding/files")
    def coding_files(project: str):
        return {"files": invoke(lambda: studio.coding.files(project))}

    @api.get("/coding/file")
    def coding_file(project: str, path: str, download: bool = False):
        file = invoke(lambda: studio.coding.file(project, path))
        if download:
            return FileResponse(file, media_type="application/octet-stream", filename=file.name,
                headers={"X-Content-Type-Options": "nosniff"})
        return PlainTextResponse(file.read_text(encoding="utf-8", errors="replace"),
            headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})

    @api.get('/voice/options')
    def voice_options():
        from app.voice_contacts import contacts
        items=[]
        for row in contacts():
            item={key:row[key] for key in ('id','name','mode','languages')};item['avatar_url']=None
            portrait=row.get('portrait') or {}
            if portrait.get('local'):item['avatar_url']='/api/voice/contacts/'+quote(row['id'])+'/avatar'
            elif portrait.get('model')=='Qwen-Image':
                try:item['avatar_url']=media_url(output_path('Qwen-Image',portrait['file']))
                except (HTTPException,KeyError):pass
            items.append(item)
        return {'items':items}

    @api.get("/voice/contacts")
    def voice_contacts():
        from app.voice_contacts import contacts
        items = contacts()
        cached = voice_previews.catalog(items)
        for item in items:
            item.pop("fingerprint", None)
            portrait = item.pop("portrait")
            item["avatar_url"] = None
            if portrait:
                if portrait.get("model") == "Qwen-Image":
                    try:
                        item["avatar_url"] = media_url(output_path("Qwen-Image", portrait["file"]))
                    except (HTTPException, KeyError):
                        pass
                elif portrait.get("local"):
                    item["avatar_url"] = "/api/voice/contacts/"+item["id"]+"/avatar"
            preview = item.pop("preview_file")
            item["preview_url"] = media_url(OUTPUTS / "TTS" / preview) if preview and (OUTPUTS / "TTS" / preview).is_file() else None
            item["previews"] = {language:dict(data,url=media_url(OUTPUTS/"TTS"/data["file"]))
                for language,data in cached[item["id"]].items()}
            if item["previews"].get("German"):
                item["preview_url"] = item["previews"]["German"]["url"]
            item["config"]["reference_url"] = "/api/voice/profiles/"+item["id"]+"/audio" if item["mode"] == "clone" else None
        return {"items": items}

    @api.post("/voice/previews")
    def prepare_language_previews(data: dict = Body(default={})):
        return invoke(lambda: voice_previews.prepare(data.get("id")))

    @api.post("/voice/contacts/{identity}")
    def voice_contact_update(identity: str, data: dict = Body(...)):
        from app.voice_contacts import update_contact
        def change():
            portrait = None
            if data.get("source"):
                # Validate the contact before writing its avatar; source tokens only reference known images.
                update_contact(identity)
                source = source_path(data["source"])
                folder = VOICES / "avatars"
                folder.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, folder / (identity+".png"))
                portrait = {"local": True}
            update_contact(identity, name=data.get("name"), portrait=portrait)
            return {"updated": True}
        return invoke(change)

    @api.post("/voice/contacts/{identity}/portrait")
    def voice_contact_portrait(identity: str, data: dict = Body(default={})):
        from app.voice_contacts import contacts, update_contact
        def generate():
            contact = next((c for c in contacts() if c["id"] == identity), None)
            if not contact:
                raise ValueError("Stimmenprofil nicht verfügbar.")
            portrait = contact.get("portrait")
            source = ROOT.parents[1] / "app" / "web" / "branding" / "voice-reference.png"
            if portrait:
                if portrait.get("model") == "Qwen-Image":
                    try:
                        source = output_path("Qwen-Image",portrait["file"])
                    except HTTPException:
                        pass
                elif portrait.get("local"):
                    local_avatar = VOICES / "avatars" / (identity+".png")
                    if local_avatar.is_file():
                        source = local_avatar
            description = str(data.get("description", "")).strip()
            if len(description) > 1000:
                raise ValueError("Bitte die Bildbeschreibung auf 1.000 Zeichen begrenzen.")
            prompt = description or (f"Create a new distinctive editorial illustration portrait for the fictional voice contact {contact['name']}. "
                "One person, head and shoulders, centered face, expressive features, tasteful pastel background, "
                "soft studio light, polished modern avatar. Square composition. No text, letters or watermark.")
            def assign(path):
                update_contact(identity,portrait={"model":"Qwen-Image","file":Path(path).name})
            return studio.editor.submit_edit(str(source),prompt,"Preview · 768",10,[],True,42,enqueue=True,on_complete=assign)
        return invoke(generate)

    @api.get("/voice/contacts/{identity}/avatar")
    def voice_contact_avatar(identity: str):
        from app.voice_contacts import contacts
        if identity not in {c["id"] for c in contacts()}:
            raise HTTPException(404, "Stimmenprofil nicht verfügbar")
        path = VOICES / "avatars" / (identity+".png")
        if not path.is_file():
            raise HTTPException(404, "Profilbild nicht verfügbar")
        return FileResponse(path, headers={"X-Content-Type-Options": "nosniff"})

    @api.get("/voice/clips")
    def voice_clips():
        clips = []
        previews = {}
        for path in (OUTPUTS / "TTS").glob("*.wav"):
            try:
                data = json.loads(path.with_suffix(".meta").read_text(encoding="utf-8"))
                if data.get("is_preview"):
                    if data.get("mode") == "preset" and data.get("language") == "German":
                        previews[data["speaker"]] = media_url(path)
                    continue
                clips.append({"id": path.stem, "url": media_url(path), "text": data["text"],
                              "speaker": data.get("speaker"), "duration": data["duration"], "time": path.stat().st_mtime})
            except (OSError, ValueError, KeyError):
                continue
        profiles = []
        for path in VOICES.glob("*.meta"):
            try:
                profile = voice_profile(path.stem)
                preview = OUTPUTS / "TTS" / profile.get("preview_file", "missing")
                profiles.append({"id": path.stem, "name": profile["name"], "transcript": profile["transcript"],
                                 "preview_url": media_url(preview) if preview.is_file() else "/api/voice/profiles/"+path.stem+"/audio"})
            except (OSError, ValueError, KeyError):
                continue
        return {"installed": studio.voice.installed(), "items": sorted(clips, key=lambda c: c["time"], reverse=True),
                "previews": previews, "profiles": profiles}

    @api.get("/voice/profiles/{identity}/audio")
    def profile_audio(identity: str):
        invoke(lambda: voice_profile(identity))
        return FileResponse(VOICES / (identity+".wav"))

    @api.post("/voice/profiles")
    def save_profile(data: dict = Body(...)):
        def save():
            name, transcript = str(data.get("name", "")).strip(), str(data.get("transcript", "")).strip()
            reference = str(data.get("reference", ""))
            source = ROOT.parents[1] / "inference/TTS" / "cache" / "references" / reference
            if not 1 <= len(name) <= 80 or not 1 <= len(transcript) <= 1000 or Path(reference).name != reference or not source.is_file():
                raise ValueError("Füge Name, Referenzaufnahme und Transkript für das Stimmenprofil hinzu.")
            avatar = source_path(data["avatar"]) if data.get("avatar") else None
            existing = data.get("profile")
            record = voice_profile(existing) if existing else {"schema":"opengym.voice-profile.v1","id":uuid.uuid4().hex,"created_at":time.time()}
            identity = record["id"]
            VOICES.mkdir(parents=True, exist_ok=True)
            temporary = VOICES / (identity+".wav.part")
            shutil.copyfile(source, temporary)
            temporary.replace(VOICES / (identity+".wav"))
            record.update(name=name, transcript=transcript, updated_at=time.time())
            record.pop("preview_file", None)
            meta = VOICES / (identity+".meta")
            temporary = meta.with_suffix(".tmp")
            temporary.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding="utf-8")
            temporary.replace(meta)
            from app.voice_contacts import update_contact
            portrait = None
            if avatar:
                (VOICES / "avatars").mkdir(parents=True, exist_ok=True)
                shutil.copy2(avatar, VOICES / "avatars" / (identity+".png"))
                portrait = {"local":True}
            update_contact(identity,name=name,portrait=portrait)
            voice_previews.prepare(identity)
            return record
        return invoke(lambda: studio.jobs.when_idle(save))

    @api.post("/voice/prepare-previews")
    def prepare_voice_previews():
        return invoke(lambda: voice_previews.prepare())

    @api.post("/voice/reference")
    async def voice_reference(file: UploadFile = File(...)):
        extension = Path(file.filename or "").suffix.lower()
        if extension not in (".wav", ".mp3", ".m4a", ".mp4", ".flac", ".ogg", ".aiff", ".aif", ".aac", ".webm", ".weba", ".opus"):
            raise HTTPException(400, "Bitte eine gültige Audioaufnahme auswählen.")
        data = await file.read(25*1024*1024+1)
        await file.close()
        if len(data) > 25*1024*1024:
            raise HTTPException(400, "Die Referenzaufnahme darf höchstens 25 MB groß sein.")
        path = ROOT.parents[1] / "inference/TTS" / "cache" / "references" / (uuid.uuid4().hex+".wav")
        path.parent.mkdir(parents=True, exist_ok=True)
        source = path.with_suffix(extension+".upload")
        source.write_bytes(data)
        def convert():
            ffmpeg = ROOT.parents[1] / "inference/TTS" / "tools" / "ffmpeg" / "ffmpeg.exe"
            result = subprocess.run([str(ffmpeg), "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
                "-t", "31", "-ac", "1", "-ar", "24000", str(path)], capture_output=True, timeout=60,
                creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode:
                raise ValueError("Die Audioaufnahme konnte nicht gelesen werden.")
            with wave.open(str(path), "rb") as audio:
                duration = audio.getnframes()/audio.getframerate()
            if not 3 <= duration <= 30:
                raise ValueError("Bitte eine Referenzaufnahme mit 3–30 Sekunden verwenden.")
        try:
            await run_in_threadpool(lambda: invoke(convert))
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        finally:
            source.unlink(missing_ok=True)
        with wave.open(str(path), "rb") as audio:
            duration = audio.getnframes()/audio.getframerate()
        return {"reference": path.name, "duration": round(duration, 3)}

    @api.post("/voice/generate")
    def voice_generate(data: dict = Body(...)):
        def action():
            selected = studio.models.engine("speech", data.get("model"))
            mode = data.get("mode", "preset")
            text = str(data.get("text", "")).strip()
            instruction = str(data.get("instruct", "")).strip()
            speaker = data.get("speaker", "Ryan")
            language = data.get("language", "German")
            if mode not in ("preset", "design", "clone") or not 1 <= len(text) <= 1200 or len(instruction) > 500:
                raise ValueError("Wähle einen Stimmenmodus und einen Text mit 1–1.200 Zeichen.")
            if speaker not in ("Ryan", "Vivian", "Serena", "Aiden", "Eric", "Dylan", "Uncle_Fu", "Ono_Anna", "Sohee"):
                raise ValueError("Wähle eine verfügbare Stimme.")
            if language not in ("Auto", "German", "English", "French", "Spanish", "Italian", "Portuguese", "Chinese", "Japanese", "Korean", "Russian"):
                raise ValueError("Wähle eine unterstützte Sprache.")
            if mode == "design" and not instruction:
                raise ValueError("Beschreibe die gewünschte Stimme.")
            request = {"mode": mode, "text": text, "language": language, "speaker": speaker, "instruct": instruction}
            if mode == "clone":
                if data.get("profile"):
                    profile = voice_profile(data["profile"])
                    request.update(reference=str(VOICES/(profile["id"]+".wav")), reference_text=profile["transcript"],
                                   profile_id=profile["id"], profile_name=profile["name"])
                else:
                    name = str(data.get("reference", ""))
                    path = ROOT.parents[1] / "inference/TTS" / "cache" / "references" / name
                    transcript = str(data.get("reference_text", "")).strip()
                    if Path(name).name != name or not path.is_file() or not 1 <= len(transcript) <= 1000:
                        raise ValueError("Wähle eine Referenzaufnahme und füge deren gesprochenen Text hinzu.")
                    request.update(reference=str(path), reference_text=transcript)
            def work(context):
                context.report(0, desc="Gebe andere Modelle frei …")
                studio.release_models()
                context.check()
                result = selected.generate(request, context)
                path = Path(result["path"])
                context.publish("Qwen3 TTS", [], [str(path), str(path.with_suffix(".meta"))], "Sprachausgabe gespeichert.", 0)
            return studio.jobs.start("Qwen3 TTS", text, 0, work, selected.unload, kind="audio")
        return invoke(action)

    return api
