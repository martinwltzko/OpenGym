"""Read the explicitly configured, Windows-user-protected download credential."""
import ctypes
import os
from pathlib import Path
from ctypes import wintypes


def token():
    if os.environ.get("HF_TOKEN"):
        return os.environ["HF_TOKEN"].strip()
    path=Path(__file__).resolve().parent/'credentials'/'huggingface.dpapi'
    if not path.is_file():
        return None
    class Blob(ctypes.Structure):
        _fields_=[('size',wintypes.DWORD),('data',ctypes.POINTER(ctypes.c_ubyte))]
    raw=path.read_bytes();buffer=ctypes.create_string_buffer(raw)
    source=Blob(len(raw),ctypes.cast(buffer,ctypes.POINTER(ctypes.c_ubyte)));result=Blob()
    crypt=ctypes.WinDLL('crypt32',use_last_error=True);kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    crypt.CryptUnprotectData.argtypes=[ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
    crypt.CryptUnprotectData.restype=wintypes.BOOL
    kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
    if not crypt.CryptUnprotectData(ctypes.byref(source),None,None,None,None,1,ctypes.byref(result)):
        raise RuntimeError('Hugging-Face-Zugang kann nicht entschlüsselt werden. Login HuggingFace.bat erneut öffnen.')
    try:
        return ctypes.string_at(result.data,result.size).decode('utf-8').strip()
    finally:
        ctypes.memset(result.data,0,result.size);kernel.LocalFree(result.data)
