"""Sequential, resumable and SHA-256 checked downloads. Requires the bandwidth proxy."""
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from local_paths import ROOT, configure

REPO = "abenzerps/Qwen-Image-2.1-Uncensored-Quantized"
REVISION = "7959e658915f52274897fb573ffeda49de8dc16b"
COMFY_COMMIT = "3b4c0b0e457cf0a51cf3038e0a6750d8f96ce251"
FILES = [
    ("qwen-image-2.1-UC-int8_convrot.safetensors", "diffusion_models/qwen-image-2.1-UC-int8_convrot.safetensors", 7256796840,
     "5bc5a6c007eff1e0d4004344a24c4af966b9d2c83d142e613b0d456ccceb19ae"),
    ("text_encoders/qwen3vl_8b_int8_convrot.safetensors", "text_encoders/qwen3vl_8b_int8_convrot.safetensors", 9350798360,
     "8bfd0f6e12abf2d2d697ecc888e5e90b0d6741d6708f05799f53afa560452e8f"),
    ("vae/qwen_image_2.1_vae_bf16.safetensors", "vae/qwen_image_2.1_vae_bf16.safetensors", 675509688,
     "bb21f7473051e1ac368515dd3f2e15cd44d7a11748ee8823e1ddca3e4876b7c9"),
]


def fetch(url, path, size=None, sha256=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    for integrity_attempt in range(2):
        if not path.is_file() or (size and path.stat().st_size != size):
            partial = path.with_name(path.name + ".part")
            for attempt in range(12):
                offset = partial.stat().st_size if partial.exists() else 0
                if size and offset == size:
                    partial.replace(path)
                    break
                print(f"Downloading {path.name}: {offset / 1e9:.2f}/{(size or 0) / 1e9:.2f} GB", flush=True)
                request = urllib.request.Request(url, headers={"Range": f"bytes={offset}-", "Accept-Encoding": "identity"})
                try:
                    with urllib.request.urlopen(request, timeout=90) as response:
                        resumed = response.status == 206
                        if resumed and not response.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
                            raise RuntimeError("Unexpected resume position")
                        if not resumed:
                            offset = 0
                        last_report = time.monotonic()
                        with partial.open("ab" if resumed else "wb") as output:
                            while chunk := response.read(65536):
                                output.write(chunk)
                                offset += len(chunk)
                                if time.monotonic() - last_report >= 30:
                                    output.flush()
                                    print(f"  {path.name}: {offset / 1e9:.2f}/{(size or offset) / 1e9:.2f} GB", flush=True)
                                    last_report = time.monotonic()
                    if size and partial.stat().st_size != size:
                        raise OSError("Incomplete transfer")
                    partial.replace(path)
                    break
                except (OSError, urllib.error.URLError) as exc:
                    if attempt == 11:
                        raise
                    print(f"Transfer interrupted ({type(exc).__name__}); resuming.", flush=True)
                    time.sleep(min(30, 2 ** min(attempt + 1, 5)))
        if not sha256:
            return
        print(f"Verifying {path.name}", flush=True)
        with path.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual == sha256:
            return
        if integrity_attempt:
            raise RuntimeError(f"Checksum mismatch after retry: {path.name}")
        path.replace(path.with_name(path.name + ".corrupt"))
        print("Checksum mismatch; downloading this file again.", flush=True)


def main():
    configure(offline=False)
    if os.environ.get("HTTPS_PROXY") != "http://127.0.0.1:8877":
        raise SystemExit("Use the model installer from Settings > Models to apply the saved 8 MB/s limit.")
    engine = ROOT / "source" / "ComfyUI"
    if not (engine / "main.py").is_file():
        archive = ROOT / "cache" / "comfyui.zip"
        fetch(f"https://codeload.github.com/Comfy-Org/ComfyUI/zip/{COMFY_COMMIT}", archive)
        with zipfile.ZipFile(archive) as bundle:
            prefix = bundle.namelist()[0].split("/")[0] + "/"
            for entry in bundle.infolist():
                relative = entry.filename.removeprefix(prefix)
                target = (engine / relative).resolve()
                if not target.is_relative_to(engine.resolve()):
                    raise RuntimeError("Invalid archive path")
                if entry.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(bundle.read(entry))
        (ROOT / "source" / "comfy-commit.txt").write_text(COMFY_COMMIT + "\n", encoding="utf-8")
    manifest = []
    for source, destination, size, sha in FILES:
        fetch(f"https://huggingface.co/{REPO}/resolve/{REVISION}/{source}", ROOT.parents[1] / "models" / "Qwen-Image" / destination, size, sha)
        manifest.append({"source": source, "path": destination, "bytes": size, "sha256": sha})
    for name in ("README.md", "SHA256SUMS"):
        fetch(f"https://huggingface.co/{REPO}/resolve/{REVISION}/{name}", ROOT.parents[1] / "models" / "Qwen-Image" / name)
    fetch("https://huggingface.co/Qwen/Qwen-Image-2.1/resolve/b3179ad355be050328e483a9dfdd9e60cd62adfa/LICENSE",
          ROOT.parents[1] / "models" / "Qwen-Image" / "LICENSE")
    (ROOT / "model-manifest.json").write_text(json.dumps({"repo": REPO, "revision": REVISION,
        "engine_commit": COMFY_COMMIT, "files": manifest}, indent=2) + "\n", encoding="utf-8")
    print("All model files downloaded and SHA-256 verified.", flush=True)


if __name__ == "__main__":
    main()
