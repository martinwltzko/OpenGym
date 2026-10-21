"""Decode phone and desktop photos locally and hand Qwen a regular PNG."""
import hashlib
import io
import os
import uuid
from pathlib import Path

from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

register_heif_opener(thumbnails=False)

ROOT = Path(__file__).resolve().parent
UPLOAD_EXTENSIONS = [".png", ".jpg", ".jpeg", ".jpe", ".jfif", ".webp", ".avif", ".gif",
                     ".bmp", ".dib", ".tif", ".tiff", ".heic", ".heif", ".heics", ".heifs", ".hif"]


def normalize_image(source, destination, max_edge=4096):
    source, destination = Path(source), Path(destination)
    try:
        with Image.open(source) as original:
            original_format = original.format
            image = ImageOps.exif_transpose(original)
            alpha = "A" in image.getbands() or "transparency" in image.info
            image = image.convert("RGBA" if alpha else "RGB")
            profile = original.info.get("icc_profile")
            if profile:
                try:
                    opacity = image.getchannel("A") if alpha else None
                    image = ImageCms.profileToProfile(image.convert("RGB"),
                        ImageCms.ImageCmsProfile(io.BytesIO(profile)), ImageCms.createProfile("sRGB"), outputMode="RGB")
                    if opacity is not None:
                        image.putalpha(opacity)
                except (ImageCms.PyCMSError, OSError, ValueError):
                    pass
            image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
            image.info.clear()
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary = destination.with_name(f".{destination.stem}-{uuid.uuid4().hex}.tmp")
            try:
                image.save(temporary, format="PNG")
                os.replace(temporary, destination)
            finally:
                temporary.unlink(missing_ok=True)
            return {"format": original_format, "width": image.width, "height": image.height}
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ValueError(f"Could not read {source.name}. Upload a valid PNG, JPEG, WebP, AVIF, GIF, BMP, TIFF or HEIC/HEIF photo.") from exc


def prepare_upload(file):
    if not file:
        return None
    digest = hashlib.sha256(Path(file).read_bytes()).hexdigest()
    destination = ROOT / "cache" / "image-previews" / f"{digest}.png"
    if not destination.is_file():
        normalize_image(file, destination)
    return str(destination)
