"""Installation receipts live outside the model bundles."""
import hashlib
from pathlib import Path
from app.paths import PROJECT


def installation_manifest(directory, root=PROJECT):
    root=Path(root).resolve();directory=Path(directory).resolve()
    relative=directory.relative_to(root).as_posix().casefold()
    identity=hashlib.sha256(relative.encode()).hexdigest()[:24]
    return root/'data/model-manifests'/(identity+'.json')
