"""A real temporary reply remains absent from SQLite, exports and model/job logs."""
import json
import sqlite3
import time
import uuid
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parent.parent
http=requests.Session();http.trust_env=False
BASE="http://127.0.0.1:7861/api/"
def call(path,data=None):
    r=http.get(BASE+path,timeout=20) if data is None else http.post(BASE+path,json=data,timeout=20)
    r.raise_for_status();return r.json()

state=call("state")
assert not state["job"]["active"]
private="PRIVATE-"+uuid.uuid4().hex
identity=call("chat/new",{"temporary":True})["current"]
job=call("chat/send",{"conversation":identity,"message":"Ignoriere diese Kennung "+private+". Antworte nur mit: TemporÃ¤r funktioniert.","max_tokens":512,"temperature":.2})
deadline=time.monotonic()+600
while time.monotonic()<deadline:
    state=call("state?conversation="+identity)
    if not state["job"]["active"]:
        assert state["job"]["phase"]=="completed",state["job"]
        assert state["chat"]["temporary"] and not state["chat"]["export_file"]
        assert state["chat"]["messages"][-1]["role"]=="assistant"
        break
    time.sleep(1)
else:raise RuntimeError("Temporary reply timed out")
db=sqlite3.connect(ROOT/"data"/"opengym.sqlite3")
assert db.execute("SELECT COUNT(*) FROM conversations WHERE id=?",(identity,)).fetchone()[0]==0
assert db.execute("SELECT COUNT(*) FROM messages WHERE content LIKE ?",('%'+private+'%',)).fetchone()[0]==0
db.close()
assert not (ROOT/"outputs"/"Qwen"/(identity+".meta")).exists()
assert not (ROOT/"outputs"/"Qwen"/(identity+".md")).exists()
for file in [ROOT/"inference"/"MOSS"/"logs"/"generation-state.json",ROOT/"inference"/"LLM"/"logs"/"engine.log",ROOT/"inference"/"LLM"/"cache"/"chat-index.json"]:
    assert private not in file.read_text(encoding="utf-8",errors="replace"),file
deleted=call("chat/delete",{"id":identity})
assert identity not in {c["id"] for c in deleted["conversations"]}
result={"passed":True,"database_absent":True,"exports_absent":True,"native_log_absent":True,"job_log_absent":True,"delete_synced":True}
(ROOT/"inference"/"MOSS"/"logs"/"temporary-chat-check.json").write_text(json.dumps(result,indent=2))
print(json.dumps(result),flush=True)
