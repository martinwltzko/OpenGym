"""Keep a hidden backend tied to the launcher that owns it."""
import ctypes
import os
import threading


def follow_parent(pid):
    if os.name != "nt":
        return

    def wait():
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        handle = kernel.OpenProcess(0x00100000, False, pid)
        if not handle or kernel.WaitForSingleObject(handle, 0xFFFFFFFF) == 0:
            os._exit(0)

    threading.Thread(target=wait, daemon=True).start()
