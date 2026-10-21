"""Read other histories during real model loading; verify SQLite owns the resulting reply."""
import json
import sqlite3
import sys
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


def main():
    before=call("state")
    assert not before["job"]["active"]
    old=before["chat"]["conversations"][-1]["id"]
    new=call("chat/new",{})["current"]
    print("CONVERSATION "+new,flush=True)
    # Navigation and creating a conversation must not create a native model process.
    import psutil
    assert not any(p.info["name"]=="llama-server.exe" for p in psutil.process_iter(["name"]))
    job=call("chat/send",{"message":"Antworte bitte nur mit: SQLite funktioniert.","conversation":new,"max_tokens":512,"temperature":.2})
    observed_loading=False
    read_during_active=False
    last=""
    deadline=time.monotonic()+600
    while time.monotonic()<deadline:
        state=call("state?conversation="+new)
        current=state["job"]
        if current["description"]!=last:
            print(current["description"],flush=True);last=current["description"]
        observed_loading |= "Loading chat model" in current["description"]
        if current["active"]:
            viewed=call("state?conversation="+old)
            assert viewed["chat"]["current"]==old
            call("chat/select",{"id":old})
            read_during_active=True
        else:
            assert current["phase"]=="completed",current
            break
        time.sleep(.5)
    else:
        raise AssertionError("Model reply timed out")
    assert "sqlite" in state["chat"]["messages"][-1]["content"].lower()
    with sqlite3.connect(ROOT/"data"/"opengym.sqlite3") as db:
        rows=db.execute("SELECT role,content FROM messages WHERE conversation_id=? ORDER BY ordinal",(new,)).fetchall()
    assert len(rows)==2 and "sqlite" in rows[-1][1].lower()
    assert observed_loading and read_during_active
    assert (ROOT/"outputs"/"Qwen"/(new+".meta")).is_file()
    report={"passed":True,"conversation":new,"sqlite_rows":len(rows),"loading_observed":True,
        "history_readable_during_generation":True,"reply_saved_to_correct_conversation":True,"reply":rows[-1][1]}
    (ROOT/"inference"/"MOSS"/"logs"/"sqlite-chat-check.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False),flush=True)


if __name__=="__main__":
    main()
