"""Loopback CONNECT proxy with a single aggregate download speed limit.

TLS stays end-to-end: this never decrypts requests or installs certificates.
Only installation subprocesses receive this proxy setting.
"""
import argparse
import json
import select
import socket
import socketserver
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class Budget:
    def __init__(self):
        self.lock = threading.Lock()
        self.tokens = 0.0
        self.last = time.monotonic()
        self.rate = 4_000_000.0
        self.last_config = 0.0
        self.total = 0

    def consume(self, size):
        while True:
            with self.lock:
                now = time.monotonic()
                if now - self.last_config >= 2:
                    try:
                        value = json.loads((ROOT / "download-settings.json").read_text())["max_megabytes_per_second"]
                        self.rate = max(0.05, min(1000, float(value))) * 1_000_000
                    except (OSError, ValueError, KeyError, TypeError):
                        pass
                    self.last_config = now
                # A modest bucket absorbs Windows background timer granularity without
                # reducing the sustained rate below the user's configured maximum.
                self.tokens = min(262144, self.tokens + (now - self.last) * self.rate)
                self.last = now
                if self.tokens >= size:
                    self.tokens -= size
                    self.total += size
                    return
                delay = (size - self.tokens) / self.rate
            time.sleep(min(0.1, max(0.001, delay)))


BUDGET = Budget()


class Tunnel(socketserver.BaseRequestHandler):
    def handle(self):
        upstream = None
        try:
            self.request.settimeout(60)
            header = b""
            while b"\r\n\r\n" not in header:
                block = self.request.recv(1)
                if not block or len(header) >= 32768:
                    return
                header += block
            method, target, _ = header.split(b"\r\n", 1)[0].decode("ascii").split(" ", 2)
            if method != "CONNECT":
                self.request.sendall(b"HTTP/1.1 405 Method Not Allowed\r\nContent-Length: 0\r\n\r\n")
                return
            host, port = target.rsplit(":", 1)
            if int(port) != 443:
                return
            upstream = socket.create_connection((host, int(port)), timeout=45)
            self.request.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            self.request.settimeout(None)
            upstream.settimeout(None)
            while True:
                ready, _, _ = select.select([self.request, upstream], [], [], 90)
                if not ready:
                    return
                for source in ready:
                    data = source.recv(65536)
                    if not data:
                        return
                    if source is upstream:
                        BUDGET.consume(len(data))
                        self.request.sendall(data)
                    else:
                        upstream.sendall(data)
        except (OSError, ValueError):
            pass
        finally:
            if upstream is not None:
                upstream.close()


class Proxy(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def report_transfer():
    previous, last = 0, time.monotonic()
    while True:
        time.sleep(5)
        now, total = time.monotonic(), BUDGET.total
        status = {"limit_MBps": BUDGET.rate / 1e6,
                  "actual_MBps": round((total - previous) / (now - last) / 1e6, 2),
                  "transferred_bytes": total}
        try:
            (ROOT / "logs" / "transfer-status.json").write_text(json.dumps(status, indent=2) + "\n")
        except OSError:
            pass
        previous, last = total, now


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8877)
    args = parser.parse_args()
    with Proxy(("127.0.0.1", args.port), Tunnel) as server:
        threading.Thread(target=report_transfer, daemon=True).start()
        print(f"Download limiter ready on 127.0.0.1:{args.port}; shared limit from download-settings.json", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
