"""Run the local Gradio backend behind Flask/Waitress; Tailscale provides HTTPS."""
from local_paths import ROOT, configure
configure()
import argparse
import json
import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

import requests
from waitress import serve
from app.server_routes import app, phone_settings
from app.paths import APPLICATION


def backend_ready():
    try:
        response = requests.get("http://127.0.0.1:7860/", timeout=2, proxies={"http": "", "https": ""})
        return response.status_code == 200 and '"OpenGym"' in response.text
    except requests.RequestException:
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--port", type=int, default=7861)
    args = parser.parse_args()
    child = None
    log = None
    try:
        if not backend_ready():
            from app.storage import migrate
            migrate()
            log = (ROOT / "logs" / "backend.log").open("w", encoding="utf-8")
            child = subprocess.Popen([sys.executable, "-s", "-u", str(APPLICATION / "backend.py"),
                                      "--owner-pid", str(os.getpid())], cwd=ROOT,
                stdout=log, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            deadline = time.monotonic() + 180
            while not backend_ready():
                if child.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("OpenGym could not start. See inference/MOSS/logs/backend.log.")
                time.sleep(0.75)
        url = f"http://127.0.0.1:{args.port}"
        print(f"Desktop studio: {url}", flush=True)
        settings = phone_settings()
        if settings.get("url"):
            print(f"Phone (Tailscale): {settings['url']}", flush=True)
        print(f"Phone QR code: {url}/phone", flush=True)
        print("Keep this window open while using the studio.", flush=True)
        if args.browser:
            import threading
            threading.Timer(1, lambda: webbrowser.open(url)).start()
        # Only Tailscale's local proxy reaches this listener. No LAN firewall change is needed.
        serve(app, host="127.0.0.1", port=args.port, threads=24, channel_timeout=3600,
              clear_untrusted_proxy_headers=False)
    finally:
        if child and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                child.kill()
        if log:
            log.close()


if __name__ == "__main__":
    main()
