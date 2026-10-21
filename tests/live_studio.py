import os
"""Real API acceptance: voice previews, shared FIFO queue, output handoff and idle release."""
import json
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
PC = "http://127.0.0.1:7861/api/"
PHONE = os.environ.get("OPENGYM_PHONE_URL", "http://127.0.0.1:7861").rstrip("/")+"/api/"
http = requests.Session()
http.trust_env = False


def call(path, data=None, phone=False):
    url = (PHONE if phone else PC)+path
    result = http.get(url, timeout=20) if data is None else http.post(url, json=data, timeout=30)
    result.raise_for_status()
    return result.json()


def main():
    assert not call("state")["job"]["active"]
    initial = call("gallery")
    source = next(p["source"] for p in initial["items"] if p["model"] == "MOSS")
    voice = call("voice/prepare-previews", {})
    moss = call("generate", {"prompt":"A cobalt blue ceramic teapot beside a green plant, warm window light, studio photograph.",
        "size":"Draft · 512", "ratio":"1:1", "steps":4, "cfg":3, "seed":43, "randomize":False, "count":1})
    edit = call("edit", {"images":[source], "prompt":"Make the teapot cobalt blue. Keep the plant, lighting and composition unchanged.",
        "size":"Preview · 768", "steps":10, "seed":44, "randomize":False}, phone=True)
    removed = call("generate", {"prompt":"Queue removal test; this request must never execute.", "steps":4})
    call("cancel", {"id":removed["submission"]["id"]}, phone=True)
    expected = [voice["id"], moss["submission"]["id"], edit["submission"]["id"]]
    state = call("state", phone=True)
    assert [entry["id"] for entry in state["job"]["queue"]] == expected[1:]
    seen, previews, stages = [], {}, []
    deadline, last = time.monotonic()+1800, ""
    while time.monotonic()<deadline:
        state = call("state")
        job = state["job"]
        if job["id"] not in seen:
            seen.append(job["id"])
        description = job["description"]
        if description != last:
            print(job["model"]+": "+description, flush=True)
            stages.append({"model":job["model"],"description":description})
            last = description
        if job.get("preview"):
            previews[job["model"]] = job["preview"]["step"]
            response = http.get("http://127.0.0.1:7861"+job["preview"]["url"], timeout=20)
            assert response.status_code==200 and response.headers["Content-Type"].startswith("image/")
        if not job["active"]:
            assert job["id"]==expected[-1] and job["phase"]=="completed", job
            break
        time.sleep(1)
    else:
        raise AssertionError("Live queued jobs timed out")
    assert seen==expected, seen
    assert "MOSS" in previews and "Qwen Image" in previews
    voices = call("voice/clips", phone=True)
    assert len(voices["previews"])==9
    final = call("gallery", phone=True)
    assert final["total"]==initial["total"]+2
    for item in final["items"][:2]:
        for key in ("url","meta_url"):
            response = http.get("http://127.0.0.1:7861"+item[key], timeout=20)
            assert response.status_code==200
    print("Waiting for the automatic 60-second idle releaseâ€¦", flush=True)
    deadline = time.monotonic()+90
    while time.monotonic()<deadline:
        state = call("state", phone=True)
        if state["job"]["memory_released"]:
            break
        time.sleep(2)
    assert state["job"]["memory_released"]
    time.sleep(3)  # Let the shared 2-second GPU sampler observe the released CUDA context.
    state = call("state", phone=True)
    processes = []
    import psutil
    for process in psutil.process_iter(["pid","exe","cmdline"]):
        try:
            exe, args = process.info["exe"] or "", " ".join(process.info["cmdline"] or [])
            if str(ROOT).lower() in exe.lower() and any(n in args for n in ("moss_worker.py","engine_boot.py","llama-server.exe","TTS\\worker.py")):
                processes.append(process.info)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    assert not processes, processes
    report = {"passed":True,"shared_queue_order":seen,"removed_queued_job_did_not_run":True,
        "live_previews":previews,"voice_previews":len(voices["previews"]),"gallery_total":final["total"],
        "idle_workers_stopped":True,"idle_resources":state["resources"],"stages":stages}
    (ROOT/"inference"/"MOSS"/"logs"/"social-studio-check.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False),flush=True)


if __name__=="__main__":
    main()
