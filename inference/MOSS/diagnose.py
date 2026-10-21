import importlib.metadata
import json
import sys
from local_paths import MODEL_DIR, ROOT, configure

configure()


def main():
    print(f"Local installation: {ROOT}\nPython: {sys.executable}")
    for name in ("torch", "diffusers", "transformers", "accelerate", "gradio", "huggingface-hub"):
        print(f"{name}: {importlib.metadata.version(name)}")
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError("No CUDA device. Update the NVIDIA driver and re-run scripts/Setup.ps1.")
    print(f"GPU: {torch.cuda.get_device_name(0)}; CUDA {torch.version.cuda}")
    print(f"VRAM: {torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f} GiB")
    check = torch.ones((16, 16), device="cuda", dtype=torch.bfloat16)
    assert float((check @ check).sum().cpu()) == 4096
    manifest = json.loads((ROOT / "model-manifest.json").read_text(encoding="utf-8"))
    for file in manifest["files"]:
        path = MODEL_DIR / file["path"]
        if not path.is_file() or path.stat().st_size != file["bytes"]:
            raise RuntimeError(f"Missing/incomplete file: {file['path']}. Use Settings > Models.")
    sys.path.insert(0, str(ROOT.parents[1] / "app" / "models" / "moss_source"))
    from gradio_app import is_model_bundle
    assert is_model_bundle(MODEL_DIR), "The model bundle is incomplete."
    print(f"Complete model: {manifest['repo']} @ {manifest['revision']}")
    print("CUDA calculation and model file checks passed.")


if __name__ == "__main__":
    main()
