"""Exercise actual reference-image editing through the shared web interface."""
import argparse
import json
import time
from pathlib import Path
from gradio_client import Client, handle_file
from PIL import Image, ImageStat

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("image")
    parser.add_argument("--url", default="http://127.0.0.1:7861")
    args = parser.parse_args()
    client = Client(args.url, verbose=False)
    started = time.monotonic()
    result = client.predict(handle_file(args.image),
        "Change the scene to a snowy winter morning. Cover the ground and greenhouse roof with fresh white snow. Keep the greenhouse, camera angle, and composition the same.",
        "Standard · 1024", 25, None, False, 42, api_name="/edit_image")
    if isinstance(result, dict) and "id" in result:
        job_id = result["id"]
        deadline = time.monotonic() + 900
        while time.monotonic() < deadline:
            state = client.predict(api_name="/generation_status")
            assert state["id"] == job_id, "A different job replaced the verification request"
            if not state["active"]:
                assert state["phase"] == "completed", state["description"]
                saved = state["results"]["Qwen Image"]
                result = [saved["images"][0], saved["files"]]
                break
            time.sleep(1)
        else:
            raise AssertionError("The verification generation did not finish in 15 minutes")
    with Image.open(result[0]) as image:
        assert image.width >= 768 and image.height >= 768
        assert max(ImageStat.Stat(image.convert("RGB")).stddev) > 10, "Blank or flat output"
        info = json.loads(image.info["qwen_parameters"])
        assert info["seed"] == 42 and info["steps"] == 25
        assert info["references"], "No reference image was used"
    report = {"success": True, "seconds": round(time.monotonic() - started, 1), "image": result[0], "metadata": info}
    (ROOT / "logs" / "webui-edit-check.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
