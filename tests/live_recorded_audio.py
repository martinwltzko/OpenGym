"""Browser recording containers normalize to the same local 24 kHz mono reference."""
import io
import json
import subprocess
import tempfile
import wave
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parent.parent
http=requests.Session();http.trust_env=False
ffmpeg=ROOT/'inference'/'TTS'/'tools'/'ffmpeg'/'ffmpeg.exe'
source=ROOT/'outputs'/'TTS'/'20261021-133318_a3ab8043c87a.wav'
references=[]
results=[]
with tempfile.TemporaryDirectory(dir=ROOT/'inference'/'MOSS'/'cache',prefix='microphone-check-') as directory:
    try:
        for extension,codec,container in [('webm','libopus','webm'),('m4a','aac','ipod'),('mp4','aac','mp4'),('weba','libopus','webm')]:
            path=Path(directory)/('aufnahme.'+extension)
            subprocess.run([str(ffmpeg),'-hide_banner','-loglevel','error','-y','-i',str(source),'-t','4.5',
                '-vn','-c:a',codec,'-f',container,str(path)],check=True,capture_output=True)
            with path.open('rb') as stream:
                response=http.post('http://127.0.0.1:7861/api/voice/reference',files={'file':(path.name,stream,'audio/mp4' if codec=='aac' else 'audio/webm')},timeout=30)
            response.raise_for_status();record=response.json();references.append(record['reference'])
            normalized=ROOT/'inference'/'TTS'/'cache'/'references'/record['reference']
            with wave.open(str(normalized),'rb') as audio:
                assert audio.getframerate()==24000 and audio.getnchannels()==1
                assert 3 <= audio.getnframes()/audio.getframerate() <= 30
            results.append({'format':extension,'duration':record['duration'],'mono_24khz':True})
        short=Path(directory)/'short.webm'
        subprocess.run([str(ffmpeg),'-hide_banner','-loglevel','error','-y','-i',str(source),'-t','1.5','-c:a','libopus',str(short)],check=True,capture_output=True)
        with short.open('rb') as stream:
            assert http.post('http://127.0.0.1:7861/api/voice/reference',files={'file':(short.name,stream)},timeout=30).status_code==400
        assert http.post('http://127.0.0.1:7861/api/voice/reference',files={'file':('empty.webm',b'')},timeout=30).status_code==400
        result={'passed':True,'recording_formats':results,'short_and_empty_rejected':True}
        (ROOT/'inference'/'TTS'/'logs'/'recorded-audio-check.json').write_text(json.dumps(result,indent=2))
        print(json.dumps(result))
    finally:
        for reference in references:(ROOT/'inference'/'TTS'/'cache'/'references'/reference).unlink(missing_ok=True)
