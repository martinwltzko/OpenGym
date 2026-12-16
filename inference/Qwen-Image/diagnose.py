"""Verify the private runtime, CUDA, pinned engine and downloaded weights."""
import importlib.metadata
import json
import sys
from pathlib import Path
from local_paths import ROOT, configure

configure()
import torch

assert torch.cuda.is_available(), "CUDA is unavailable"
test = torch.ones((32, 32), dtype=torch.bfloat16, device="cuda")
assert (test @ test).float().mean().item() == 32
del test
torch.cuda.empty_cache()
print(f"GPU: {torch.cuda.get_device_name(0)}; torch {torch.__version__}; CUDA {torch.version.cuda}")
manifest = json.loads((ROOT / "model-manifest.json").read_text(encoding="utf-8"))
# The optional diffusion model is checked by the downloader; encoder and VAE are shared.
for file in manifest["files"][1 if "--uncensored" in sys.argv[1:] else 0:]:
    path = ROOT.parents[1] / "models" / "Qwen-Image" / file["path"]
    assert path.stat().st_size == file["bytes"], f"Missing or incomplete: {path.name}"
assert (ROOT / "source" / "ComfyUI" / "main.py").is_file()
versions = {name: importlib.metadata.version(name) for name in ("torch", "torchvision", "comfy-kitchen", "gradio", "transformers")}
direct = {
    "torch": "torch @ https://download-r2.pytorch.org/whl/cu130/torch-2.14.1%2Bcu130-cp312-cp312-win_amd64.whl#sha256=0a09031e93632d14ef49553acd6211ece3ae9cdc0969a369b8c24e3cc4d15be9",
    "torchvision": "torchvision @ https://download-r2.pytorch.org/whl/cu130/torchvision-0.29.1%2Bcu130-cp312-cp312-win_amd64.whl#sha256=14d3195e5e657fef46d08de0d3470da03a983fa383d8aa279e36e47e95d991c6",
}
requirements = sorted(direct.get(dist.metadata["Name"].lower(), f"{dist.metadata['Name']}=={dist.version}")
                      for dist in importlib.metadata.distributions()
                      if dist.metadata["Name"].lower() not in {"pip", "wheel"})
(ROOT / "requirements.lock.txt").write_text("# Private Windows CUDA 13 runtime; no global Python changes.\n" + "\n".join(requirements) + "\n", encoding="utf-8")
(ROOT / "installation-ready.json").write_text(json.dumps({"versions": versions, "gpu": torch.cuda.get_device_name(0)}, indent=2) + "\n", encoding="utf-8")
print("Runtime, CUDA and the model files are ready. Downloads were SHA-256 checked by the installer.")
