"""Verify a real image through the local web interface after model verification finishes."""
import json
import time
from local_paths import OUTPUT_DIR, ROOT, configure

configure()


def main():
    marker = ROOT / "model-manifest.json"
    if not marker.exists():
        print("Waiting for all model downloads and checksum verification...", flush=True)
    while not marker.exists():
        time.sleep(5)
    from gradio_client import Client
    print("Testing the local web interface with a 512x512, 50-step generation.", flush=True)
    client = Client("http://127.0.0.1:7860", download_files=False, verbose=False)
    prompt = ("A small glass greenhouse in a mossy forest at sunrise, warm golden light, "
              "ferns and delicate wildflowers, beautiful architectural details, "
              "atmospheric cinematic photograph, no people.")
    before = set(OUTPUT_DIR.glob("*.png"))
    started = time.monotonic()
    job = client.submit(prompt=prompt, size="Draft · 512", ratio="1:1", steps=50, cfg=3,
                        seed=42, randomize=False, count=1, negative="",
                        memory="Low memory · recommended for 12 GB", api_name="/generate")
    result = job.result()
    job_id = result["id"]
    deadline = time.monotonic() + 1200
    while time.monotonic() < deadline:
        result = client.predict(api_name="/generation_status")
        assert result["id"] == job_id
        if not result["active"]:
            assert result["phase"] == "completed", result["description"]
            break
        time.sleep(2)
    else:
        raise AssertionError("The generation did not finish in 20 minutes")
    from PIL import Image
    matches = []
    for path in set(OUTPUT_DIR.glob("*.png")) - before:
        with Image.open(path) as image:
            record = json.loads(image.info.get("moss_parameters", "{}"))
            if record.get("parameters", {}).get("prompt") != prompt:
                continue
            assert image.size == (512, 512)
            assert record["parameters"]["seed"] == 42
            assert record["parameters"]["steps"] == 50
            assert json.loads(path.with_suffix(".meta").read_text(encoding="utf-8"))["parameters"] == record
            assert max(hi - lo for lo, hi in image.convert("RGB").getextrema()) > 10
            matches.append(path)
    assert matches, "No valid PNG with embedded generation settings was saved."
    report = {"success": True, "image": str(matches[0]), "steps": 50, "seed": 42,
              "elapsed_seconds": round(time.monotonic() - started, 2), "status": result["description"]}
    (ROOT / "logs" / "webui-generation-check.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
