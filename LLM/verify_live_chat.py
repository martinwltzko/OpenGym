import os
"""Exercise actual Qwen3.8 streaming, history, busy gating and cancellation."""
import json
import ctypes
import time
from pathlib import Path
from gradio_client import Client
from llm_engine import MODEL_NAME

ROOT = Path(__file__).resolve().parent


def main():
    pc = Client("http://127.0.0.1:7861", verbose=False, download_files=False)
    phone = Client(os.environ.get("OPENGYM_PHONE_URL", "http://127.0.0.1:7861"), verbose=False, download_files=False)
    pc.predict(api_name="/chat_new")
    conversation = phone.predict(api_name="/chat_state")["current"]
    observations = []

    def wait(job_id, cancel_after_text=False):
        deadline, last, chunks = time.monotonic()+600, "", set()
        cancelled = False
        while time.monotonic() < deadline:
            state = phone.predict(api_name="/generation_status")
            assert state["id"] == job_id
            if state["description"] != last:
                print(state["description"], flush=True)
                last = state["description"]
            a = pc.predict(api_name="/chat_state")
            b = phone.predict(api_name="/chat_state")
            assert a["current"] == b["current"] == conversation
            # The two independent requests can observe consecutive token updates.
            text = a["messages"][-1]["content"] if a["messages"] else ""
            if text and not text.startswith(("Loading", "Writing")):
                chunks.add(text)
                if cancel_after_text and state["active"] and not cancelled:
                    print("Cancelling from the phone client", flush=True)
                    phone.predict(api_name="/cancel_generation")
                    cancelled = True
            if not state["active"]:
                assert state["phase"] == ("cancelled" if cancel_after_text else "completed"), state["description"]
                final_a = pc.predict(api_name="/chat_state")
                final_b = phone.predict(api_name="/chat_state")
                assert final_a["messages"] == final_b["messages"]
                return final_a, len(chunks)
            time.sleep(0.4)
        raise AssertionError("Chat job timed out")

    result = pc.predict("Mein Testwort lautet Sonnenblume. Bestätige es bitte in einem kurzen deutschen Satz.",
                         conversation, 512, 0.7, api_name="/chat_send")
    job = result[1]
    final, chunks = wait(job["id"])
    assert "sonnenblume" in final["messages"][-1]["content"].lower()
    observations.append({"test": "first_reply", "streamed_versions": chunks, "detail": final["detail"]})
    result = phone.predict("Wie lautete mein Testwort? Antworte nur mit dem Wort.",
                            conversation, 512, 0.7, api_name="/chat_send")
    final, chunks = wait(result[1]["id"])
    assert "sonnenblume" in final["messages"][-1]["content"].lower()
    assert len(final["messages"]) == 4
    observations.append({"test": "multi_turn_across_devices", "detail": final["detail"]})

    result = pc.predict("Erkläre die Jahreszeiten ausführlich in mindestens 800 Wörtern.",
                         conversation, 1024, 0.7, api_name="/chat_send")
    rejected = 0
    for action in (
        lambda: phone.predict("Another chat", conversation, 512, 0.7, api_name="/chat_send"),
        lambda: phone.predict("A blue mug", "Draft · 512", "1:1", 4, 3, 42, False, 1, "",
                              "Low memory · recommended for 12 GB", api_name="/generate"),
    ):
        try:
            action()
        except Exception as exc:
            assert "already running" in str(exc), str(exc)
            rejected += 1
        else:
            raise AssertionError("Overlapping model request was accepted")
    final, chunks = wait(result[1]["id"], cancel_after_text=True)
    assert final["messages"][-1]["content"].endswith("*Reply stopped.*")
    worker = json.loads((ROOT / "logs" / "worker.json").read_text(encoding="utf-8"))
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenProcess(0x00100000, False, worker["pid"])
    try:
        assert not handle or kernel.WaitForSingleObject(handle, 3000) == 0
    finally:
        if handle:
            kernel.CloseHandle(handle)
    meta = ROOT.parent / "outputs" / "Qwen" / f"{conversation}.meta"
    data = json.loads(meta.read_text(encoding="utf-8"))
    assert data["messages"][-1]["status"] == "cancelled"
    assert meta.with_suffix(".md").is_file()
    report = {"passed": True, "model": MODEL_NAME, "observations": observations,
              "overlapping_requests_rejected": rejected, "cross_device_cancel": True,
              "native_worker_stopped": True, "conversation_meta": str(meta), "partial_reply_saved": True}
    (ROOT / "logs" / "live-chat-check.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
