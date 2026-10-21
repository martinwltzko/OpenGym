import os
"""Check localhost and tailnet access to shared outputs and chat state."""
import json
from pathlib import Path
import requests
from gradio_client import Client

ROOT = Path(__file__).resolve().parent


def main():
    http = requests.Session()
    http.trust_env = False
    states, reports = [], []
    for base in ("http://127.0.0.1:7861", os.environ.get("OPENGYM_PHONE_URL", "http://127.0.0.1:7861")):
        health = http.get(base + "/studio-health", timeout=10)
        health.raise_for_status()
        assert health.json()["name"] == "OpenGym" and health.json()["backend_ready"]
        page = http.get(base + "/", timeout=10)
        assert '"OpenGym"' in page.text
        client = Client(base, verbose=False, download_files=False)
        chat = client.predict(api_name="/chat_state")
        states.append((chat["current"], chat["messages"]))
        if chat.get("export_file"):
            export = Path(chat["export_file"])
            response = http.get(base + "/gradio_api/file=" + str(export), timeout=20)
            response.raise_for_status()
            assert response.content == export.read_bytes()
        info = client.view_api(return_format="dict", print_info=False)
        assert len(info["named_endpoints"]["/chat_send"]["parameters"]) == 4
        count = 0
        for model in ("MOSS", "Qwen-Image"):
            for path in sorted((ROOT.parent / "outputs" / model).glob("*.meta")):
                response = http.get(base + "/gradio_api/file=" + str(path), timeout=20)
                response.raise_for_status()
                assert response.json() == json.loads(path.read_text(encoding="utf-8"))
                count += 1
        reports.append({"url": base, "health": True, "meta_downloads": count, "chat_api": True,
                        "conversation_download": bool(chat.get("export_file"))})
    assert states[0] == states[1]
    report = {"passed": True, "devices_share_conversation": True, "routes": reports}
    (ROOT / "logs" / "route-check.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
