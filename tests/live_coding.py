"""Real OpenCode + local Qwen integration: a tool must actually create the requested file."""
import json
import time
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parent.parent
http=requests.Session();http.trust_env=False
BASE="http://127.0.0.1:7861/api/"
def call(path,data=None):
    response=http.get(BASE+path,timeout=20) if data is None else http.post(BASE+path,json=data,timeout=20)
    response.raise_for_status()
    return response.json()

deadline=time.monotonic()+90
while True:
    try:
        call("coding/state")
        break
    except requests.RequestException:
        if time.monotonic()>deadline:raise
        time.sleep(1)
project=call("coding/projects",{"name":"OpenCode-Demo"})
job=call("coding/send",{"project":project["id"],"fresh":True,
    "message":"Erstelle mit dem write-Tool eine Datei hallo.py im Projektordner. Inhalt exakt: print('Hallo aus OpenGym') mit Zeilenumbruch. Keine weiteren Dateien und keine Shell-Befehle. Antworte danach kurz auf Deutsch."})
deadline=time.monotonic()+1500
last=""
while time.monotonic()<deadline:
    state=call("state")
    coding=call("coding/state?project="+project["id"])
    run=coding["runs"][-1]
    signature=str((state["job"]["description"],len(run["events"]),run["status"]))
    if signature!=last:
        print(signature,flush=True);last=signature
    if not state["job"]["active"]:
        assert run["status"]=="complete",run
        assert (Path(project["path"])/"hallo.py").read_text().strip()=="print('Hallo aus OpenGym')"
        assert any(e["type"]=="tool_use" and e["part"]["state"]["status"]=="completed" for e in run["events"]),run
        result={"passed":True,"project":project,"tools":[e["part"]["tool"] for e in run["events"] if e["type"]=="tool_use"],"run":run}
        (ROOT/"inference"/"OpenCode"/"live-check.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps({"passed":True,"tools":result["tools"],"file":project["path"]+"/hallo.py"}),flush=True)
        break
    time.sleep(2)
else:raise RuntimeError("OpenCode live test timed out")
