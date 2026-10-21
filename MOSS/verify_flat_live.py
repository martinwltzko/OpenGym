import os
"""Verify both real image engines publish flat PNG/.meta pairs through OpenGym."""
import json
import argparse
import time
from pathlib import Path
from gradio_client import Client, handle_file
from PIL import Image

ROOT = Path(__file__).resolve().parent
OUTPUTS = ROOT.parent / "outputs"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=["MOSS", "Qwen-Image"])
    args = parser.parse_args()
    pc = Client("http://127.0.0.1:7861", verbose=False, download_files=False)
    phone = Client(os.environ.get("OPENGYM_PHONE_URL", "http://127.0.0.1:7861"), verbose=False, download_files=False)
    records = []
    for model in args.models:
        if model == "MOSS":
            reply = pc.predict("A red ceramic teapot beside a green plant, warm window light, studio photograph.",
                "Draft · 512", "1:1", 4, 3, 42, False, 1, "", "Low memory · recommended for 12 GB", api_name="/generate")
        else:
            reply = pc.predict(handle_file(str(ROOT.parent / "Qwen-Image" / "examples" / "greenhouse.png")),
                "Change this scene to a snowy winter morning. Keep the greenhouse and composition.",
                "Preview · 768", 10, None, False, 42, api_name="/edit_image")
        job_id = reply["id"]
        print(f"{model}: admitted {job_id}", flush=True)
        frames, previous = set(), ""
        deadline = time.monotonic()+900
        while time.monotonic() < deadline:
            state = phone.predict(api_name="/generation_status")
            assert state["id"] == job_id
            if state["description"] != previous:
                print(f"{model}: {state['description']}", flush=True)
                previous = state["description"]
            if state.get("preview"):
                frames.add(state["preview"]["step"])
            if not state["active"]:
                assert state["phase"] == "completed", state["description"]
                break
            time.sleep(1)
        else:
            raise AssertionError("Image job timed out")
        key = "MOSS" if model == "MOSS" else "Qwen Image"
        result = state["results"][key]
        path = Path(result["images"][0])
        meta = path.with_suffix(".meta")
        assert path.parent == OUTPUTS / model
        assert sorted(result["files"]) == sorted([str(path), str(meta)])
        record = json.loads(meta.read_text(encoding="utf-8"))
        assert record["model"] == model
        with Image.open(path) as image:
            assert json.loads(image.info["opengym_meta"]) == record
            assert max(hi-lo for lo, hi in image.convert("RGB").getextrema()) > 10
            dimensions = image.size
        if model == "Qwen-Image":
            assert "workflow" in record and record["parameters"]["references"]
        records.append({"model": model, "image": str(path), "meta": str(meta),
                        "dimensions": dimensions, "preview_steps_seen": sorted(frames)})
        (ROOT / "logs" / f"flat-live-{model}.json").write_text(json.dumps(records[-1], indent=2), encoding="utf-8")
    report = {"passed": True, "engines": records, "cross_device_status": True}
    (ROOT / "logs" / "flat-live-check.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
