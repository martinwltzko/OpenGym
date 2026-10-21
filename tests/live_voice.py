"""Real Voice Design and reuse of a saved clone without another reference upload."""
import json
import time
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parent.parent
http=requests.Session();http.trust_env=False
BASE="http://127.0.0.1:7861/api/"


def call(path,data=None):
    r=http.get(BASE+path,timeout=20) if data is None else http.post(BASE+path,json=data,timeout=25)
    r.raise_for_status();return r.json()


def main():
    assert not call("state")["job"]["active"]
    voices=call("voice/clips")
    profile=next(v for v in voices["profiles"] if v["name"]=="Demo Â· OpenGym-Stimme")
    modes=[{"mode":"design","text":"Dies ist ein kurzer Sprachtest.","language":"German",
        "speaker":"Ryan","instruct":"A calm, warm female voice with clear diction."},
        {"mode":"clone","text":"Dies ist die gespeicherte OpenGym Teststimme.","language":"German",
         "speaker":"Ryan","profile":profile["id"]}]
    records=[]
    for request in modes:
        job=call("voice/generate",request)
        last=""
        deadline=time.monotonic()+300
        while time.monotonic()<deadline:
            state=call("state")
            current=state["job"]
            if current["description"]!=last:
                print(request["mode"]+": "+current["description"],flush=True);last=current["description"]
            if not current["active"]:
                assert current["phase"]=="completed",current
                break
            time.sleep(1)
        else: raise AssertionError("Voice request timed out")
        path=next(p for p in current["results"]["Qwen3 TTS"]["files"] if p.endswith(".wav"))
        metadata=http.get("http://127.0.0.1:7861"+path[:-4]+".meta",timeout=15).json()
        assert metadata["mode"]==request["mode"] and metadata["duration"]>0
        if request["mode"]=="clone": assert metadata["profile_id"]==profile["id"]
        records.append({"mode":request["mode"],"duration":metadata["duration"],"file":path})
    report={"passed":True,"preset_previews":len(voices["previews"]),"saved_profile_reused_without_upload":True,"outputs":records}
    (ROOT/"inference"/"TTS"/"logs"/"voice-check.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False),flush=True)


if __name__=="__main__": main()
