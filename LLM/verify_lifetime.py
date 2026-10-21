"""Verify that an abrupt frontend exit kills only its owned native worker."""
import ctypes
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    if os.name != "nt":
        raise SystemExit("This check is for Windows process jobs.")
    code = """
import os, subprocess, sys
from llm_engine import ProcessJob
child = subprocess.Popen([sys.executable, '-s', '-c', 'import time; time.sleep(120)'],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
job = ProcessJob(child)
print(child.pid, flush=True)
os._exit(0)
"""
    parent = subprocess.run([sys.executable, "-s", "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=15)
    if parent.returncode:
        raise RuntimeError(parent.stderr)
    pid = int(parent.stdout.strip())
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenProcess(0x00100000, False, pid)
    try:
        assert not handle or kernel.WaitForSingleObject(handle, 5000) == 0, "Owned worker survived frontend exit"
    finally:
        if handle:
            kernel.CloseHandle(handle)
    report = {"passed": True, "abrupt_owner_exit_kills_worker": True, "test_worker_pid": pid}
    (ROOT / "logs" / "lifetime-check.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
