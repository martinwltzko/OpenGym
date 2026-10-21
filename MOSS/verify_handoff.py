import os
"""Verify a resident chat worker is released before an image worker starts."""
import ctypes
import json
import time
from pathlib import Path
import requests
from gradio_client import Client

ROOT = Path(__file__).resolve().parent


def alive(pid):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenProcess(0x00100000, False, pid)
    try:
        return bool(handle and kernel.WaitForSingleObject(handle, 0) == 258)
    finally:
        if handle:
            kernel.CloseHandle(handle)


def main():
    pc = Client("http://127.0.0.1:7861", verbose=False, download_files=False)
    phone = Client(os.environ.get("OPENGYM_PHONE_URL", "http://127.0.0.1:7861"), verbose=False, download_files=False)
    deadline = time.monotonic()+180
    while time.monotonic() < deadline:
        state = pc.predict(api_name="/generation_status")
        if not state["active"]:
            assert state["phase"] == "completed" and state.get("kind") == "chat"
            break
        time.sleep(1)
    else:
        raise AssertionError("The UI chat did not finish")
    worker = json.loads((ROOT.parent / "LLM" / "logs" / "worker.json").read_text(encoding="utf-8"))
    assert alive(worker["pid"])
    http = requests.Session()
    http.trust_env = False
    assert http.get("http://127.0.0.1:8190/v1/models", timeout=5).status_code == 401
    result = pc.predict("A small blue cup, test image.", "Draft · 512", "1:1", 2, 3, 42, False, 1, "",
                         "Low memory · recommended for 12 GB", api_name="/generate")
    print("Switching from the resident chat model to MOSS", flush=True)
    deadline = time.monotonic()+30
    while alive(worker["pid"]) and time.monotonic() < deadline:
        time.sleep(0.2)
    assert not alive(worker["pid"]), "Chat worker survived the model switch"
    phone.predict(api_name="/cancel_generation")
    deadline = time.monotonic()+30
    while time.monotonic() < deadline:
        state = pc.predict(api_name="/generation_status")
        assert state["id"] == result["id"]
        if not state["active"]:
            assert state["phase"] == "cancelled"
            break
        time.sleep(0.2)
    else:
        raise AssertionError("Image cancellation did not release the slot")
    report = {"passed": True, "resident_chat_released_before_image": True,
              "image_start_cancelled_from_other_device": True, "internal_llm_requires_auth": True}
    (ROOT / "logs" / "handoff-check.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
