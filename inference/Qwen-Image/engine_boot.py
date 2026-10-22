"""Launch the pinned local engine with all state in Qwen-Image."""
import ctypes
import json
import os
import runpy
import shutil
import sys
import threading
import time
from local_paths import ROOT, configure

configure()


def watch_owner(pid):
    # Exit even if Windows terminates the web UI without running Python's atexit hooks.
    if os.name == "nt":
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        handle = kernel.OpenProcess(0x00100000, False, pid)
        if not handle:
            os._exit(0)
        if kernel.WaitForSingleObject(handle, 0xFFFFFFFF) == 0:
            os._exit(0)
    else:
        while True:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                os._exit(0)
            time.sleep(1)


if __name__ == "__main__":
    owner, port = int(sys.argv[1]), sys.argv[2]
    threading.Thread(target=watch_owner, args=(owner,), daemon=True).start()
    engine = ROOT / "source" / "ComfyUI"
    sys.path.insert(0, str(engine))
    os.chdir(engine)
    for folder in ("cache/comfy-temp", "cache/comfy-user", "cache/comfy-output", "custom_nodes"):
        (ROOT / folder).mkdir(parents=True, exist_ok=True)
    memory_nodes=ROOT/'custom_nodes'/'OpenGymMemory'
    memory_nodes.mkdir(exist_ok=True)
    shutil.copyfile(ROOT/'memory_nodes.py',memory_nodes/'__init__.py')
    model_paths=ROOT/'cache/model-paths.yaml'
    model_paths.write_text(json.dumps({'opengym':{'base_path':str(ROOT.parents[1]/'models/Qwen-Image'),
        'diffusion_models':'diffusion_models','text_encoders':'text_encoders','vae':'vae','is_default':True}}),encoding='utf-8')
    sys.argv = [str(engine / "main.py"), "--listen", "127.0.0.1", "--port", port,
                "--base-directory", str(ROOT), "--input-directory", str(ROOT / "inputs"),
                "--extra-model-paths-config", str(model_paths),
                "--output-directory", str(ROOT / "cache" / "comfy-output"),
                "--temp-directory", str(ROOT / "cache" / "comfy-temp"),
                "--user-directory", str(ROOT / "cache" / "comfy-user"),
                "--disable-auto-launch", "--disable-all-custom-nodes", "--disable-api-nodes",
                "--whitelist-custom-nodes", "OpenGymMemory",
                "--preview-method", "latent2rgb", "--preview-size", "512"]
    runpy.run_path(str(engine / "main.py"), run_name="__main__")
