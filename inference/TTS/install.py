"""Fresh private 12-Hz Qwen3-TTS installation; no original TTS project is needed."""
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parents[1]
sys.path.insert(0,str(PROJECT/"inference/Audio"))
import install as shared


def main():
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1",8877))==0:
            raise RuntimeError("Ein anderer Installer lÃ¤uft bereits.")
    (ROOT/"logs").mkdir(parents=True,exist_ok=True)
    with (ROOT/"logs/install.log").open("a",encoding="utf-8") as log:
        proxy=subprocess.Popen([sys.executable,"-s","-u",str(PROJECT/"inference/MOSS/download_proxy.py")],
            stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            for _ in range(100):
                try:
                    with socket.create_connection(("127.0.0.1",8877),timeout=.2):break
                except OSError:time.sleep(.1)
            for name in ("Qwen3-TTS-12Hz-1.7B-CustomVoice","Qwen3-TTS-12Hz-1.7B-VoiceDesign","Qwen3-TTS-12Hz-1.7B-Base"):
                shared.weights("Qwen3 TTS","Qwen/"+name,PROJECT/"models/Qwen3-TTS"/name)
            python=ROOT/"runtime/python.exe"
            ready=ROOT/"runtime-ready.json"
            if not ready.is_file():
                if not python.is_file():
                    base=next((PROJECT/"inference/MOSS/runtime").glob("cpython-3.12.*-windows-x86_64-none"))
                    shutil.copytree(base,python.parent,ignore=shutil.ignore_patterns("site-packages","__pycache__","Scripts"),dirs_exist_ok=True)
                env=os.environ.copy();env.update(HTTPS_PROXY="http://127.0.0.1:8877",HTTP_PROXY="http://127.0.0.1:8877",
                    ALL_PROXY="http://127.0.0.1:8877",UV_CONCURRENT_DOWNLOADS="1",UV_HTTP_TIMEOUT="180",
                    UV_CACHE_DIR=str(PROJECT/"inference/Audio/cache/uv"),PYTHONNOUSERSITE="1",PYTHONUTF8="1",
                    TEMP=str(PROJECT/"inference/Audio/cache"),TMP=str(PROJECT/"inference/Audio/cache"))
                shared.state(stage="runtime",provider="Qwen3 TTS",description="Installiere private TTS-Laufzeit",file="",file_total=0)
                shared.run([python,"torch==2.7.1+cu128","torchaudio==2.7.1+cu128","--index-url","https://download.pytorch.org/whl/cu128"],env)
                shared.run([python,"qwen-tts==0.1.1","imageio-ffmpeg==0.6.0","setuptools<81","cryptography==50.0.2"],env)
                binary=next((python.parent/"Lib/site-packages/imageio_ffmpeg/binaries").glob("ffmpeg*.exe"))
                target=ROOT/"tools/ffmpeg/ffmpeg.exe";target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(binary,target)
                ready.write_text(json.dumps({"created_at":time.time(),"qwen_tts":"0.1.1"},indent=2),encoding="utf-8")
            # Existing portable runtimes also need authenticated voice-file encryption.
            probe=subprocess.run([str(python),"-s","-c","from cryptography.hazmat.primitives.ciphers.aead import AESGCM"],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
            if probe.returncode:
                env=os.environ.copy();env.update(HTTPS_PROXY="http://127.0.0.1:8877",HTTP_PROXY="http://127.0.0.1:8877",
                    ALL_PROXY="http://127.0.0.1:8877",UV_CONCURRENT_DOWNLOADS="1",PYTHONNOUSERSITE="1",PYTHONUTF8="1")
                shared.run([python,"cryptography==50.0.2"],env)
            shared.state(stage="ready",provider="Qwen3 TTS",description="Qwen3 TTS ist installiert",file_total=0)
        finally:
            proxy.terminate()
            try:proxy.wait(timeout=10)
            except subprocess.TimeoutExpired:proxy.kill()


if __name__=="__main__":main()
