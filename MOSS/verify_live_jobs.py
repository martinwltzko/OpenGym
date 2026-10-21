import os
"""Check a real running studio job through two independent API clients."""
import argparse
import json
from pathlib import Path
from gradio_client import Client, handle_file
from gradio_client.exceptions import AppError

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-busy", action="store_true")
    args = parser.parse_args()
    phone = Client(os.environ.get("OPENGYM_PHONE_URL", "http://127.0.0.1:7861"), verbose=False)
    desktop = Client("http://127.0.0.1:7861", verbose=False)
    first = phone.predict(api_name="/generation_status")
    second = desktop.predict(api_name="/generation_status")
    assert first["id"] == second["id"] and first["phase"] == second["phase"]
    assert phone.session_hash != desktop.session_hash
    record = {"job": first["id"], "model": first["model"], "phase": first["phase"],
              "progress": first["progress"], "description": first["description"],
              "different_sessions": True, "same_job": True}
    if args.check_busy:
        assert first["active"], "Start a generation before checking admission"
        rejected = []
        requests = [("MOSS", ["This request must be rejected", "Draft · 512", "1:1", 2, 3, 42, False, 1, "",
                              "Low memory · recommended for 12 GB"], "/generate"),
                    ("Qwen Image", [handle_file(str(ROOT.parent / "Qwen-Image" / "examples" / "greenhouse.png")),
                                    "This request must be rejected", "Standard · 1024", 10, None, False, 42], "/edit_image")]
        for model, values, endpoint in requests:
            try:
                desktop.predict(*values, api_name=endpoint)
            except AppError as exc:
                assert "already running" in str(exc), str(exc)
                rejected.append(model)
            else:
                raise AssertionError(f"A second {model} request was accepted")
        assert desktop.predict(api_name="/generation_status")["id"] == first["id"]
        record["rejected_new_requests"] = rejected
    report_file = ROOT / "logs" / "live-job-checks.json"
    records = json.loads(report_file.read_text(encoding="utf-8")) if report_file.exists() else []
    records.append(record)
    report_file.write_text(json.dumps(records, indent=2), encoding="utf-8")
    print(json.dumps(record))


if __name__ == "__main__":
    main()
