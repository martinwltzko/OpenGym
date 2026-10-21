"""Exercise real decoders and Gradio preprocessing without loading a model."""
import json
from pathlib import Path

from local_paths import configure, ROOT
configure()
from image_inputs import normalize_image, prepare_upload
from PIL import Image
import gradio as gr
from gradio.data_classes import ImageData


def main():
    directory = ROOT / "cache" / "format-check"
    directory.mkdir(parents=True, exist_ok=True)
    with Image.open(ROOT / "examples" / "greenhouse.png") as original:
        base = original.convert("RGB").resize((320, 192))
    cases = [
        ("photo.jpg", "JPEG", base, {}), ("photo.JPEG", "JPEG", base, {}),
        ("photo.png", "PNG", base.convert("RGBA"), {}),
        ("photo.webp", "WEBP", base, {}), ("photo.avif", "AVIF", base, {}),
        ("photo.bmp", "BMP", base, {}), ("photo.tif", "TIFF", base, {}),
        ("phone.heic", "HEIF", base, {}), ("phone.heif", "HEIF", base, {}),
        ("cmyk.jpg", "JPEG", base.convert("CMYK"), {}),
        ("animated.gif", "GIF", base, {"save_all": True, "append_images": [Image.new("RGB", base.size, "red")], "duration": 100}),
        ("multipage.tiff", "TIFF", base, {"save_all": True, "append_images": [Image.new("RGB", base.size, "red")]}),
    ]
    exif = Image.Exif()
    exif[274] = 6
    cases.append(("rotated.jpg", "JPEG", base, {"exif": exif}))
    paletted = Image.new("P", (320, 192), 0)
    paletted.info["transparency"] = 0
    cases.append(("transparent.gif", "GIF", paletted, {"transparency": 0}))
    component = gr.Image(type="filepath", image_mode=None, format="png")
    results = []
    for name, format_name, image, options in cases:
        file = directory / name
        image.save(file, format=format_name, **options)
        # The previous RGBA preprocessing attempted to encode RGBA as JPEG here.
        preprocessed = component.preprocess(ImageData(path=str(file), orig_name=file.name))
        assert Path(preprocessed).is_file(), name
        output = directory / f"{name}.normalized.png"
        metadata = normalize_image(preprocessed, output)
        with Image.open(output) as decoded:
            expected = (192, 320) if name == "rotated.jpg" else (320, 192)
            assert decoded.format == "PNG" and decoded.size == expected, name
            assert decoded.mode in ("RGB", "RGBA"), name
            if name == "transparent.gif":
                assert decoded.getpixel((0, 0))[3] == 0
        assert Path(prepare_upload(str(file))).is_file()
        results.append({"file": name, **metadata})
    invalid = directory / "invalid.heic"
    invalid.write_bytes(b"not an image")
    try:
        normalize_image(invalid, directory / "invalid.png")
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid image was accepted")
    record = {"passed": len(results), "corrupt_file_rejected": True, "formats": results}
    (ROOT / "logs" / "format-check.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
