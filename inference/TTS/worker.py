"""One local voice request. Exiting releases the complete TTS CUDA context."""
import io
import base64
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parents[1]))


def report(progress, description):
    print("OPENGYM_EVENT " + json.dumps({"progress": progress, "description": description}), flush=True)


def main():
    request = json.loads(sys.stdin.read() if sys.argv[1]=='-' else Path(sys.argv[1]).read_text(encoding='utf-8'))
    started = time.monotonic()
    report(.05, "Lade Qwen3 TTS …")
    import soundfile as sf
    import torch
    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    from qwen_tts import Qwen3TTSModel
    names = {"preset": "Qwen3-TTS-12Hz-1.7B-CustomVoice", "design": "Qwen3-TTS-12Hz-1.7B-VoiceDesign",
             "clone": "Qwen3-TTS-12Hz-1.7B-Base"}
    model, loaded_mode = None, None
    clone_prompts = {}
    output = ROOT.parents[1] / "outputs" / "TTS"
    if request.get('output_plugin'):
        identity=request['output_plugin']
        if not re.fullmatch(r'[a-z][a-z0-9-]{1,47}',identity):raise ValueError('Invalid plugin output namespace')
        output=ROOT.parents[1]/'outputs/plugins'/identity
    temporary=request.get('temporary') is True
    if temporary and not request.get('owner'):raise ValueError('Temporary voice notes need a conversation owner.')
    if not temporary:output.mkdir(parents=True, exist_ok=True)
    items = request.get("batch_items") or request.get("preview_items") or [dict(request, speaker=speaker)
        for speaker in (request.get("preview_speakers") or [request["speaker"]])]
    clips = []
    batches = []
    for index, item in enumerate(items):
        if not batches or len(batches[-1]) >= request.get('batch_size',4) or batches[-1][0][1]["mode"] != item["mode"]:
            batches.append([])
        batches[-1].append((index,item))
    for batch in batches:
        index,item = batch[0]
        if loaded_mode != item["mode"]:
            if model is not None:
                del model
                clone_prompts.clear()
                import gc
                gc.collect()
                torch.cuda.empty_cache()
            report(index/len(items), "Lade Qwen3 TTS …")
            model = Qwen3TTSModel.from_pretrained(str(request.get("model_paths", {}).get(item["mode"], ROOT.parents[1] / "models" / "Qwen3-TTS" / names[item["mode"]])),
                device_map="cuda:0", dtype=torch.float16, attn_implementation="sdpa")
            loaded_mode = item["mode"]
        speaker = item.get("speaker", "Ryan")
        if request.get('batch_items'):
            print('OPENGYM_ITEM '+json.dumps({'id':item['batch_line']['_queue_id'],'status':'running'}),flush=True)
        label = item.get("contact_name", speaker)
        report(.05+.9*index/len(items), f"Hörprobe {index+1}/{len(items)} · {label} · {item['language']}" if item.get("is_preview") else "Erzeuge Sprachausgabe …")
        many = len(batch) > 1
        common = {"text": [r["text"] for _,r in batch] if many else item["text"],
                  "language": [r["language"] for _,r in batch] if many else item["language"]}
        if request.get('owner') and request['owner']['scope'].startswith(('chat:','roleplay:')):
            common['max_new_tokens']=384  # 12 Hz: a small margin above 30 s; publication rejects overlong WAVs.
        if item.get("is_preview"):
            common["max_new_tokens"] = 192
        with torch.inference_mode():
            if item["mode"] == "preset":
                wavs, rate = model.generate_custom_voice(**common,
                    speaker=[r["speaker"] for _,r in batch] if many else speaker,
                    instruct=[r["instruct"] for _,r in batch] if many else item["instruct"] or None)
            elif item["mode"] == "design":
                wavs, rate = model.generate_voice_design(**common, instruct=item["instruct"])
            else:
                prompts = []
                for _,row in batch:
                    key = (row["reference"],row["reference_text"])
                    if key not in clone_prompts:
                        clone_prompts[key] = model.create_voice_clone_prompt(ref_audio=row["reference"],ref_text=row["reference_text"])
                    prompts.append(clone_prompts[key][0])
                wavs, rate = model.generate_voice_clone(**common, voice_clone_prompt=prompts)
        for audio_index,(index,item) in enumerate(batch):
            name = datetime.now().strftime("%Y%m%d-%H%M%S") + "_" + request["id"][:10] + (f"_{index}" if len(items)>1 else "")
            path = output / (name + ".wav")
            buffer=io.BytesIO();sf.write(buffer,wavs[audio_index],rate,format='WAV')
            metadata = {"schema": "opengym.voice.v1", "model": names[item["mode"]],
                "created_at": datetime.now().astimezone().isoformat(), "duration": round(len(wavs[audio_index])/rate, 2),
                "sample_rate": rate, "seconds": round(time.monotonic()-started, 2),
                **{key: value for key, value in item.items() if key not in ("id", "preview_speakers", "preview_items", "batch_items", "model_paths")},
                "speaker": item["speaker"] if item["mode"] == "preset" else None}
            # Fixed-size envelope, calculated from the generated samples before encryption.
            import numpy as np
            samples=np.asarray(wavs[audio_index]);samples=np.abs(samples).reshape(len(samples),-1).max(axis=1)
            peaks=[float(part.max()) if len(part) else 0.0 for part in np.array_split(samples,42)]
            maximum=max(max(peaks),.001)
            metadata['waveform']=[round(peak/maximum,3) for peak in peaks]
            from app.voice_output import publish_voice
            if temporary:
                from app.chat_voice import MAX_VOICE_SECONDS
                if len(wavs[audio_index])/rate>MAX_VOICE_SECONDS:raise ValueError('Die Sprachnachricht überschreitet 30 Sekunden.')
                clip={'data':base64.b64encode(buffer.getvalue()).decode('ascii'),'metadata':metadata}
            else:
                path=publish_voice(buffer.getvalue(),metadata,output,owner=request.get('owner'),name=name,root=ROOT.parents[1])
                clip={"path": str(path), "metadata": metadata}
            clips.append(clip)
            if request.get('batch_items'): print('OPENGYM_CLIP '+json.dumps(clip),flush=True)
    print("OPENGYM_RESULT " + json.dumps({**({} if temporary else {"path":clips[-1]['path']}), "clips": clips}), flush=True)


if __name__ == "__main__":
    main()
