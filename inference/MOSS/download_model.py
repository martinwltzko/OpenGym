"""Pinned official model, sequential resumable HTTPS transfers through the shared limiter."""
import fnmatch
import hashlib
import json
import os
import time
import urllib.error
import urllib.request

from local_paths import MODEL_DIR, ROOT, configure

REPO = "OpenMOSS-Team/MOSS-Image-SFT"
REVISION = "c32bea2a87bc0d491d0412d7fad34e3a5b2ab3c4"
PATTERNS = ["model_index.json", "pipeline_moss_image.py", "scheduler/*",
            "text_encoder/*", "tokenizer/*", "transformer/*", "vae/*", "LICENSE", "README.md"]


def fetch(file):
    path = MODEL_DIR / file["path"]
    expected = file["bytes"]
    if path.is_file() and path.stat().st_size == expected:
        print(f"Already downloaded: {file['path']}", flush=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    url = f"https://huggingface.co/{REPO}/resolve/{REVISION}/{file['path']}"
    for attempt in range(12):
        offset = partial.stat().st_size if partial.exists() else 0
        if offset == expected:
            partial.replace(path)
            return
        print(f"Downloading {file['path']}: {offset/1e9:.2f}/{expected/1e9:.2f} GB", flush=True)
        request = urllib.request.Request(url, headers={"Range": f"bytes={offset}-", "Accept-Encoding": "identity"})
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                resumed = response.status == 206
                if resumed:
                    content_range = response.headers.get("Content-Range", "")
                    if not content_range.startswith(f"bytes {offset}-"):
                        raise RuntimeError("Unexpected server resume position.")
                else:
                    offset = 0
                last_report = time.monotonic()
                with partial.open("ab" if resumed else "wb") as output:
                    while chunk := response.read(65536):
                        output.write(chunk)
                        offset += len(chunk)
                        if time.monotonic() - last_report >= 30:
                            output.flush()
                            print(f"  {file['path']}: {offset/1e9:.2f}/{expected/1e9:.2f} GB ({100*offset/expected:.1f}%)", flush=True)
                            last_report = time.monotonic()
            if partial.stat().st_size != expected:
                raise OSError("Incomplete response; resuming.")
            partial.replace(path)
            print(f"Downloaded: {file['path']}", flush=True)
            return
        except (OSError, urllib.error.URLError) as exc:
            if attempt == 11:
                raise
            print(f"Connection interrupted ({type(exc).__name__}); resuming in a few seconds.", flush=True)
            time.sleep(min(30, 2 ** min(attempt + 1, 5)))


def main():
    configure(offline=False)
    if os.environ.get("HTTPS_PROXY") != "http://127.0.0.1:8877":
        raise SystemExit("Use the model installer from Settings > Models to apply the saved download limit.")
    request = urllib.request.Request(f"https://huggingface.co/api/models/{REPO}/revision/{REVISION}?blobs=true")
    with urllib.request.urlopen(request, timeout=90) as response:
        info = json.load(response)
    manifest = [{"path": file["rfilename"], "bytes": file["size"],
                 "sha256": (file.get("lfs") or {}).get("sha256")}
                for file in info["siblings"]
                if any(fnmatch.fnmatch(file["rfilename"], pattern) for pattern in PATTERNS)]
    print(f"Model: {REPO} @ {REVISION}; {sum(f['bytes'] for f in manifest)/1e9:.2f} GB", flush=True)
    for file in manifest:
        fetch(file)
    for file in manifest:
        if file["sha256"]:
            for attempt in range(2):
                print(f"Verifying {file['path']}", flush=True)
                path = MODEL_DIR / file["path"]
                with path.open("rb") as stream:
                    actual = hashlib.file_digest(stream, "sha256").hexdigest()
                if actual == file["sha256"]:
                    break
                if attempt:
                    raise RuntimeError(f"Checksum mismatch after retry: {file['path']}; expected {file['sha256']}, got {actual}.")
                print(f"Checksum mismatch; re-downloading only {file['path']}.", flush=True)
                path.replace(path.with_name(path.name + ".corrupt"))
                fetch(file)
    (ROOT / "model-manifest.json").write_text(json.dumps({
        "repo": REPO, "revision": REVISION, "files": manifest,
    }, indent=2) + "\n", encoding="utf-8")
    print(f"Model ready: {len(manifest)} files, all published SHA-256 checksums verified.", flush=True)


if __name__ == "__main__":
    main()
