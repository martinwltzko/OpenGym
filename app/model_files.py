"""Installation receipts live outside the model bundles."""
import hashlib
from pathlib import Path
from app.paths import PROJECT


def installation_manifest(directory, root=PROJECT):
    root=Path(root).resolve();directory=Path(directory).resolve()
    models=(root/'models').resolve()
    if directory.is_relative_to(models):
        relative=(Path('models')/directory.relative_to(models)).as_posix().casefold()
    else:
        relative=directory.relative_to(root).as_posix().casefold()
    identity=hashlib.sha256(relative.encode()).hexdigest()[:24]
    return root/'data/model-manifests'/(identity+'.json')
