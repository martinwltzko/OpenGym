"""OpenGym's flat, per-model output library and one metadata sidecar per image."""
import json
import os
import time
import uuid
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_ROOT = ROOT / "outputs"
MODELS = ("MOSS", "Qwen-Image", "Qwen")


def model_directory(model):
    if model not in MODELS:
        raise ValueError("Unknown output model.")
    folder = OUTPUT_ROOT / model
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def image_record(model, parameters, workflow=None, **extra):
    record = {"schema": "opengym.image.v1", "model": model,
              "created_at": datetime.now().astimezone().isoformat(), "parameters": parameters}
    if workflow is not None:
        record["workflow"] = workflow
    record.update(extra)
    return record


def publish_image(source, model, parameters, workflow=None, owner=None):
    """Publish the .meta first; the gallery sees only a complete PNG/.meta pair."""
    from PIL import Image, PngImagePlugin
    folder = model_directory(model)
    stem = f"{datetime.now():%Y%m%d-%H%M%S}_{uuid.uuid4().hex[:12]}"
    if owner:
        from app.chat_assets import ChatAssets
        owner=ChatAssets.owner(owner['scope'],owner['token'])
        stem=f"{datetime.now():%Y%m%d-%H%M%S}_{owner['token']}_{uuid.uuid4().hex[:12]}"
    image_path, meta_path = folder / f"{stem}.png", folder / f"{stem}.meta"
    temporary_image, temporary_meta = folder / f".{stem}.png.tmp", folder / f".{stem}.meta.tmp"
    record = image_record(model, parameters, workflow)
    if owner:record['owner']=owner
    text = json.dumps(record, ensure_ascii=False, indent=2)
    from app.privacy import get_vault
    vault=get_vault(OUTPUT_ROOT.parent)
    scope=owner['scope'] if owner and vault.protected(owner['scope']) else None
    try:
        if isinstance(source, Image.Image):image=source.copy()
        else:
            with Image.open(source) as original:image=original.copy()
        info = PngImagePlugin.PngInfo()
        info.add_text("opengym_meta", text)
        info.add_text("moss_parameters" if model == "MOSS" else "qwen_parameters",
                      json.dumps(parameters, ensure_ascii=False))
        if workflow is not None:
            info.add_text("prompt", json.dumps(workflow, ensure_ascii=False))
        if scope:
            import io
            buffer=io.BytesIO();image.save(buffer,format='PNG',pnginfo=info)
            vault.register_file(image_path,scope);vault.register_file(meta_path,scope)
            temporary_image.write_bytes(vault.seal(scope,buffer.getvalue(),'image/png'))
            temporary_meta.write_bytes(vault.seal(scope,(text+'\n').encode('utf-8'),'application/json'))
        else:
            image.save(temporary_image, format="PNG", pnginfo=info)
            temporary_meta.write_text(text + "\n", encoding="utf-8")
        temporary_meta.replace(meta_path)
        temporary_image.replace(image_path)
    finally:
        temporary_image.unlink(missing_ok=True)
        temporary_meta.unlink(missing_ok=True)
    return str(image_path), str(meta_path)


def migrate_legacy():
    """Move finished legacy images after bundling their original JSON documents."""
    moved, mapping = [], {}
    for model, legacy in (("MOSS", ROOT / "MOSS" / "outputs"),
                          ("Qwen-Image", ROOT / "Qwen-Image" / "outputs")):
        destination = model_directory(model)
        migrated_folders = set()
        for source in sorted(legacy.glob("*/*.png")):
            if source.parent.name == "edits":
                continue
            folder = source.parent.resolve()
            if folder.parent != legacy.resolve():
                raise RuntimeError("Legacy output is outside its model directory.")
            parameters, workflow, documents = {}, None, {}
            for sidecar in folder.glob("*.json"):
                try:
                    documents[sidecar.name] = json.loads(sidecar.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    documents[sidecar.name] = sidecar.read_text(encoding="utf-8", errors="replace")
            parameters = documents.get("parameters.json", {})
            workflow = documents.get("workflow.json")
            stamp = source.stat().st_mtime
            stem = f"{datetime.fromtimestamp(stamp):%Y%m%d-%H%M%S}_{folder.name}_{source.stem}"
            image_path, meta_path = destination / f"{stem}.png", destination / f"{stem}.meta"
            if image_path.exists():
                raise RuntimeError(f"Migration destination already exists: {image_path}")
            record = image_record(model, parameters, workflow, legacy_documents=documents,
                                  migrated_from=str(source.relative_to(ROOT)))
            meta_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            os.replace(source, image_path)
            mapping[str(source)] = str(image_path)
            moved.append(str(image_path))
            migrated_folders.add(folder)
        # Only delete sidecars once every image from their folder has been migrated.
        for folder in legacy.iterdir() if legacy.exists() else []:
            if folder.resolve() in migrated_folders and not list(folder.glob("*.png")):
                expected = {"parameters.json", "workflow.json"}
                files = list(folder.iterdir())
                if all(file.is_file() and file.name in expected for file in files):
                    for file in files:
                        file.unlink()
                    folder.rmdir()
        if legacy.exists() and not any(legacy.iterdir()):
            legacy.rmdir()
    model_directory("Qwen")
    return {"images_migrated": len(moved), "mapping": mapping}


if __name__ == "__main__":
    print(json.dumps(migrate_legacy(), ensure_ascii=False, indent=2))
