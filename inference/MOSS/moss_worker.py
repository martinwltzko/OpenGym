"""Run MOSS inference off the web server and publish only complete output folders."""
from local_paths import ROOT, OUTPUT_DIR, configure
configure()
import contextlib
import base64
import io
import json
import os
import sys
from pathlib import Path
from process_lifetime import follow_parent

follow_parent(int(sys.argv[1]))
sys.path.insert(0, str(ROOT.parents[1] / "app" / "models" / "moss_source"))
sys.path.insert(0, str(ROOT.parents[1]))
from app.output_store import publish_image
with contextlib.redirect_stdout(sys.stderr):
    from gradio_app import GenerationConfig, ModelRunner
    from PIL import Image, PngImagePlugin
    from moss_preview import MossPreview

staging = ROOT / "cache" / "moss-runs"
staging.mkdir(parents=True, exist_ok=True)
runner = ModelRunner(staging, local_files_only=True)


def emit(request_id, kind, **values):
    sys.__stdout__.write("MOSS_EVENT " + json.dumps({"id": request_id, "type": kind, **values}) + "\n")
    sys.__stdout__.flush()


for line in sys.stdin:
    request = json.loads(line)
    request_id = request["id"]
    previewer = None
    temporary=request.get('temporary') is True
    try:
        owner=request.get('owner')
        staged=request.get('staged') is True
        if staged and not owner:raise ValueError('Staged images need a conversation owner.')
        if temporary and not owner:raise ValueError('Temporary images need a conversation owner.')
        if owner:
            from app.chat_assets import ChatAssets
            owner=ChatAssets.owner(owner['scope'],owner['token'])
        from app.privacy import get_vault
        vault=get_vault(ROOT.parents[1])
        scope=owner['scope'] if owner and vault.protected(owner['scope']) else None
        request_staging=staging/owner['token'] if owner else staging
        if owner and not temporary:
            vault.register_cache(ROOT/'cache/live-previews'/request_id,owner['scope'])
            vault.register_cache(request_staging,owner['scope'])
        runner.output_dir=request_staging
        def progress(value, desc="Working…", **_):
            global previewer
            if not staged and not temporary and desc == "Encoding prompt" and (previewer is None or previewer.scheduler is not runner.pipe.scheduler):
                if previewer is not None:
                    previewer.restore()
                previewer = MossPreview(runner.pipe, ROOT / "cache" / "live-previews" / request_id,
                    lambda path, step, total, milliseconds: emit(request_id, "preview", path=path,
                        step=step, total=total, milliseconds=round(milliseconds, 2)),
                    encrypt=(lambda raw:vault.seal(scope,raw,'image/jpeg')) if scope else None)
                previewer.install()
            emit(request_id, "progress", value=value, description=desc)

        with contextlib.redirect_stdout(io.StringIO() if temporary else sys.stderr), contextlib.redirect_stderr(io.StringIO() if temporary else sys.stderr):
            def temporary_publish(images,record):
                encoded=[]
                for image in images:
                    buffer=io.BytesIO();image.save(buffer,format='PNG')
                    encoded.append(base64.b64encode(buffer.getvalue()).decode('ascii'))
                return encoded,None
            def staged_publish(images,record):
                from app.staged_images import stage_images
                return stage_images(images,record,request_staging,
                    seal=(lambda raw,mime:vault.seal(scope,raw,mime)) if scope else None)
            def encrypted_publish(images,record):
                record['preview_token']=request_id
                pairs=[publish_image(image,'MOSS',record,owner=owner) for image in images]
                return [pair[0] for pair in pairs],pairs[0][1]
            paths, metadata, message = runner.generate(request["model"], GenerationConfig(**request["config"]), progress,
                publish=temporary_publish if temporary else staged_publish if staged else encrypted_publish if scope else None)
            if temporary or scope or staged:
                emit(request_id,'result',images=paths,metadata=metadata,message=message)
                continue
            folder = Path(metadata).parent.resolve()
            if not folder.is_relative_to(request_staging.resolve()) or any(Path(path).resolve().parent != folder for path in paths):
                raise RuntimeError("Invalid MOSS output folder.")
            record = json.loads(Path(metadata).read_text(encoding="utf-8"))
            record['preview_token']=request_id
            published, sidecars = [], []
            for path in paths:
                saved, sidecar = publish_image(path, "MOSS", record,owner=owner)
                published.append(saved)
                sidecars.append(sidecar)
            for path in [*paths, metadata]:
                Path(path).unlink()
            folder.rmdir()
            if owner:request_staging.rmdir()
        emit(request_id, "result", images=published, metadata=sidecars[0], message=message)
    except Exception as exc:
        import traceback
        if not temporary:traceback.print_exc(file=sys.stderr)
        emit(request_id, "error", message='Temporäre Bildgenerierung fehlgeschlagen.' if temporary else str(exc))
    finally:
        if previewer is not None:
            previewer.restore()
