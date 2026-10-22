"""Publish complete WAV/metadata pairs, sealing private audio before its first disk write."""
import json
import io
import wave
import uuid
from datetime import datetime
from pathlib import Path


def publish_voice(raw,metadata,output,owner=None,name=None,root=None):
    from app.chat_assets import ChatAssets
    from app.privacy import get_vault
    output=Path(output).resolve();root=Path(root).resolve() if root else Path(__file__).resolve().parents[1]
    outputs=(root/'outputs').resolve()
    if not output.is_relative_to(outputs):raise ValueError('Ungültiger Sprachausgabeordner.')
    record=dict(metadata)
    if owner:
        owner=ChatAssets.owner(owner['scope'],owner['token']);record['owner']=owner
        if owner['scope'].startswith(('chat:','roleplay:')):
            from app.chat_voice import MAX_VOICE_SECONDS
            with wave.open(io.BytesIO(raw),'rb') as audio:duration=audio.getnframes()/audio.getframerate()
            if duration>MAX_VOICE_SECONDS:raise ValueError('Die Sprachnachricht überschreitet 30 Sekunden. Bitte kürzer formulieren; sie wurde nicht abgeschnitten oder gespeichert.')
        name=datetime.now().strftime('%Y%m%d-%H%M%S')+'_'+owner['token']+'_'+uuid.uuid4().hex[:12]
    if not isinstance(name,str) or Path(name).name!=name or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in name):raise ValueError('Ungültiger Ausgabename.')
    vault=get_vault(root);scope=owner['scope'] if owner and vault.protected(owner['scope']) else None
    output.mkdir(parents=True,exist_ok=True);path=output/(name+'.wav');sidecar=path.with_suffix('.meta')
    encoded=json.dumps(record,ensure_ascii=False,indent=2).encode('utf-8')
    if scope:
        vault.register_file(path,scope);vault.register_file(sidecar,scope)
        raw=vault.seal(scope,raw,'audio/wav');encoded=vault.seal(scope,encoded,'application/json')
    temporary=path.with_suffix('.wav.part');meta_temp=sidecar.with_suffix('.meta.part')
    try:
        temporary.write_bytes(raw);meta_temp.write_bytes(encoded)
        meta_temp.replace(sidecar);temporary.replace(path)
    except BaseException:
        path.unlink(missing_ok=True);sidecar.unlink(missing_ok=True);raise
    finally:temporary.unlink(missing_ok=True);meta_temp.unlink(missing_ok=True)
    return path
