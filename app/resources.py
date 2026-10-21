"""One lightweight sampler for every browser, with no per-client GPU subprocesses."""
import csv
import io
import os
import subprocess
import threading
import time

import psutil


class ResourceMonitor:
    def __init__(self):
        self.lock = threading.Lock()
        self.latest = {}
        threading.Thread(target=self._run, daemon=True, name="resource-monitor").start()

    def _run(self):
        while True:
            ram = psutil.virtual_memory()
            data = {"cpu_percent": psutil.cpu_percent(), "ram_used": ram.total-ram.available,
                    "ram_total": ram.total, "ram_percent": ram.percent, "sampled_at": time.time(), "gpu": None}
            try:
                result = subprocess.run(["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw",
                    "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=4,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                if result.returncode == 0:
                    row = next(csv.reader(io.StringIO(result.stdout)))
                    def number(value):
                        try:
                            return float(value.strip())
                        except ValueError:
                            return None
                    data["gpu"] = dict(zip(("name", "percent", "used_mb", "total_mb", "temperature", "power_w"),
                                           [row[0].strip(), *[number(v) for v in row[1:]]]))
            except (OSError, subprocess.TimeoutExpired, StopIteration, ValueError):
                pass
            with self.lock:
                self.latest = data
            time.sleep(2)

    def snapshot(self):
        with self.lock:
            return dict(self.latest)
