"""Build distributable local plugin ZIPs from reviewable source directories."""
from pathlib import Path
import sys
import zipfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.plugins import PluginManager
for source in (ROOT/'plugins/src').iterdir():
    if not (source/'plugin.json').is_file():continue
    destination=ROOT/'plugins'/(source.name+'.zip');destination.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(destination.with_suffix('.zip.part'),'w',zipfile.ZIP_DEFLATED) as archive:
        for path in source.rglob('*'):
            if path.is_file() and '__pycache__' not in path.parts and path.suffix!='.pyc':
                archive.write(path,path.relative_to(source).as_posix())
    PluginManager.inspect(destination.with_suffix('.zip.part'))
    destination.with_suffix('.zip.part').replace(destination)
    print(destination.name)
