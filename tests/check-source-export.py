"""Check a source-only export using the installed interpreter, without copying personal state."""
import argparse
import json
import sys
from pathlib import Path

parser=argparse.ArgumentParser();parser.add_argument('project');args=parser.parse_args()
project=Path(args.project).resolve();sys.path.insert(0,str(project))
assert not (project/'data').exists()
assert not (project/'inference/MOSS/phone-access.json').exists()
assert not list(project.rglob('*.dpapi'))
import app
assert Path(app.__file__).resolve().is_relative_to(project)
from app import backend
assert backend.ROOT.resolve()==project/'inference'/'MOSS'
assert all(not model['installed'] for model in backend.models.snapshot()['providers'])
assert not backend.settings.snapshot()['tailscale']['enabled']
assert all(not plugin['enabled'] for plugin in backend.plugins.snapshot())
backend.build_app()
assert backend.editor is not None
from app.server_routes import app as web
with web.test_client() as client:
    assert client.get('/').status_code==200
    assert client.get('/assets/plugins.js').status_code==200
    assert client.get('/assets/settings.js').status_code==200
    assert client.get('/assets/theme.js').status_code==200
    assert client.get('/assets/theme.css').status_code==200
print(json.dumps({'source':str(project),'weights_installed':False,'tailscale_enabled':False,'plugins_enabled':False,'ui_built':True}))
