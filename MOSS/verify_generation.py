"""Exercise the installed pipeline on the real CUDA GPU and save the result."""
import json
import sys
import time
from local_paths import MODEL_DIR, OUTPUT_DIR, ROOT, configure

configure()
sys.path.insert(0, str(ROOT / "source"))


def main():
    import torch
    from gradio_app import GenerationConfig
    from moss_engine import MossEngine
    print("Running an offline 512x512 CUDA smoke generation (2 steps).", flush=True)
    start = time.monotonic()
    runner = MossEngine()
    config = GenerationConfig(
        prompt="A red ceramic teapot on a wooden table, soft window light, studio photograph.",
        width=512, height=512, steps=2, cfg=3.0, seed=42, offload="sequential",
    )
    images, metadata, status = runner.generate(str(MODEL_DIR), config, lambda *args, **kwargs: None)
    from PIL import Image
    with Image.open(images[0]) as image:
        assert image.size == (512, 512)
        assert max(channel[1] - channel[0] for channel in image.convert("RGB").getextrema()) > 10
    record = {"success": True, "gpu": torch.cuda.get_device_name(0),
              "seconds": round(time.monotonic() - start, 2),
              "image": str(images[0]), "metadata": str(metadata),
              "note": "2-step smoke generation verifies inference, not final image quality."}
    (ROOT / "logs" / "generation-check.json").write_text(json.dumps(record, indent=2) + "\n")
    runner.unload()
    print(status, flush=True)
    print("Offline CUDA inference passed.", flush=True)


if __name__ == "__main__":
    main()
