"""Per-conversation encrypted storage. PIN derivation and picture decryption belong to the browser."""
import threading
from pathlib import Path

from app.paths import PROJECT

_vaults={}
_lock=threading.RLock()


def get_vault(root=PROJECT):
    from app.privacy.vault import Vault
    root=Path(root).resolve()
    with _lock:
        if root not in _vaults:_vaults[root]=Vault(root)
        return _vaults[root]
