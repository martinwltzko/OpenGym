"""Windows CurrentUser DPAPI credentials. Public APIs return presence, never values."""
import ctypes
import json
import re
import threading
import time
from ctypes import wintypes as w
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def protect(data, decrypt=False):
    class Blob(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]
    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    result = Blob()
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    if decrypt:
        function = crypt.CryptUnprotectData
        function.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                             ctypes.c_void_p, w.DWORD, ctypes.POINTER(Blob)]
    else:
        function = crypt.CryptProtectData
        function.argtypes = [ctypes.POINTER(Blob), w.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p,
                             ctypes.c_void_p, w.DWORD, ctypes.POINTER(Blob)]
    function.restype = w.BOOL
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise RuntimeError("Der Schlüssel konnte für diesen Windows-Benutzer nicht verarbeitet werden.")
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        ctypes.memset(result.data, 0, result.size)
        kernel.LocalFree(result.data)
        ctypes.memset(buffer, 0, len(data))


class Credentials:
    def __init__(self, root=ROOT):
        self.root = Path(root)
        self.directory = self.root / "data" / "credentials"
        self.lock = threading.RLock()

    def path(self, identity):
        if not isinstance(identity, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", identity):
            raise ValueError("Schlüssel-ID: Kleinbuchstaben, Ziffern, Bindestrich oder Unterstrich.")
        if identity == "huggingface":
            return self.root / "inference" / "Audio" / "credentials" / "huggingface.dpapi"
        return self.directory / (identity + ".dpapi")

    def get(self, identity):
        path = self.path(identity)
        with self.lock:
            return protect(path.read_bytes(), decrypt=True).decode("utf-8") if path.is_file() else None

    def has(self, identity):
        return self.path(identity).is_file()

    def save(self, identity, value, label=None):
        path = self.path(identity)
        value = str(value or "").strip()
        if not 1 <= len(value) <= 8192:
            raise ValueError("Bitte einen gültigen API-Schlüssel eingeben.")
        if identity == "huggingface" and not value.startswith("hf_"):
            raise ValueError("Hugging-Face-Token beginnen mit hf_.")
        encrypted = protect(value.encode("utf-8"))
        with self.lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".tmp")
            temporary.write_bytes(encrypted)
            temporary.replace(path)
            index = self._index()
            index[identity] = {"label": str(label or identity)[:80], "updated_at": time.time()}
            self.directory.mkdir(parents=True, exist_ok=True)
            temp = self.directory / "index.tmp"
            temp.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
            temp.replace(self.directory / "index.json")
        return {"id": identity, "saved": True}

    def _index(self):
        try:
            return json.loads((self.directory / "index.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def public(self):
        with self.lock:
            index = self._index()
            if self.has("huggingface"):
                index.setdefault("huggingface", {"label": "Hugging Face", "updated_at": None})
            return [dict(value, id=key, configured=self.has(key)) for key, value in index.items()]


    def delete(self, identity):
        with self.lock:
            self.path(identity).unlink(missing_ok=True)
            index = self._index()
            index.pop(identity, None)
            self.directory.mkdir(parents=True, exist_ok=True)
            temp = self.directory / "index.tmp"
            temp.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
            temp.replace(self.directory / "index.json")
        return {"deleted": True}
