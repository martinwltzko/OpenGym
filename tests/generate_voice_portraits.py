"""Queue distinct fictional Qwen Image portraits and attach central outputs to voice contacts."""
import io
import json
import sys
import time
from pathlib import Path
import requests
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from app.voice_contacts import contacts,REGISTRY
http=requests.Session();http.trust_env=False
BASE="http://127.0.0.1:7861/api/"
def call(path,data=None):
    r=http.get(BASE+path,timeout=30) if data is None else http.post(BASE+path,json=data,timeout=30)
    r.raise_for_status();return r.json()

descriptions={
    "Ryan":"a friendly man in his forties with short copper hair, a red beard and a forest green sweater, warm cream background",
    "Vivian":"a confident East Asian woman with a sharp black bob haircut and a lavender jacket, lilac background",
    "Serena":"a smiling woman with dark brown skin, long curly black hair and a coral blouse, warm peach background",
    "Aiden":"a young Black man with close cropped hair, round wire glasses and a navy hoodie, pale blue background",
    "Eric":"an East Asian man with wavy dark hair, rectangular glasses and a rust orange shirt, sand background",
    "Dylan":"a cheerful East Asian young man with tousled brown hair and a yellow sweater, sage green background",
    "Uncle_Fu":"an older East Asian man with silver hair, a neat moustache and a teal cardigan, muted turquoise background",
    "Ono_Anna":"a young Japanese woman with short chestnut hair, round earrings and a rose pink sweater, soft pink background",
    "Sohee":"a Korean woman with long black hair with one silver streak and a sky blue blouse, pale periwinkle background",
}
image=Image.new("RGB",(512,512),"#eeebf4")
draw=ImageDraw.Draw(image);draw.ellipse((145,60,365,280),fill="#bab1cc");draw.ellipse((50,275,460,680),fill="#bab1cc")
buffer=io.BytesIO();image.save(buffer,format="PNG")
r=http.post(BASE+"upload",files={"files":("portrait-reference.png",buffer.getvalue(),"image/png")},timeout=30)
r.raise_for_status();source=r.json()["images"][0]["source"]
pending={}
for c in contacts():
    if c.get("portrait"):
        continue
    appearance=descriptions.get(c.get("speaker"),"a friendly fictional person with copper rimmed glasses, shoulder length auburn hair and a moss green jacket, pale gold background")
    tag="OpenGym voice contact "+c["id"]+". "
    prompt=tag+"Replace the silhouette with a polished editorial illustration portrait of "+appearance+". Head and shoulders, centered, face fully visible, square avatar composition. Distinct expressive facial features, soft studio lighting, subtle painterly texture. One fictional person only. No text, no letters, no watermark, no frame."
    job=call("edit",{"images":[source],"prompt":prompt,"size":"Preview Â· 768","steps":10,"randomize":False,"seed":1400+len(pending)})
    pending[c["id"]]=tag
    print("QUEUED "+c["name"]+" "+str(job.get("submission",{})),flush=True)
deadline=time.monotonic()+7200
while pending and time.monotonic()<deadline:
    try:saved=json.loads(REGISTRY.read_text(encoding="utf-8"))
    except (ValueError,OSError):saved={}
    changed=False
    for meta in (ROOT/"outputs"/"Qwen-Image").glob("*.meta"):
        try:
            record=json.loads(meta.read_text(encoding="utf-8"))
            parameters=record.get("parameters",{})
            parameters=parameters.get("parameters",parameters)
            prompt=parameters.get("prompt",parameters.get("instruction",""))
            for identity,tag in list(pending.items()):
                if prompt.startswith(tag) and meta.with_suffix(".png").is_file():
                    saved.setdefault(identity,{})["portrait"]={"model":"Qwen-Image","file":meta.with_suffix(".png").name}
                    del pending[identity];changed=True
                    print("READY "+identity,flush=True)
        except (ValueError,OSError,AttributeError):pass
    if changed:
        temp=REGISTRY.with_suffix(".tmp")
        temp.write_text(json.dumps(saved,ensure_ascii=False,indent=2),encoding="utf-8");temp.replace(REGISTRY)
    time.sleep(3)
assert not pending,pending
print("ALL PORTRAITS READY",flush=True)
