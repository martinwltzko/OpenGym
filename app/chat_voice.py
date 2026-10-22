"""Explicit, bounded local voice-note requests; models cannot choose file paths or speakers."""
import json
import re
from pathlib import Path

MAX_VOICE_SECONDS=30
MAX_VOICE_CHARS=280
MAX_VOICE_WORDS=45

LANGUAGES=('Auto','German','English','French','Spanish','Italian','Portuguese','Chinese','Japanese','Korean','Russian')
VOICE_SCHEMA={'type':'object','properties':{'requests':{'type':'array','maxItems':1,'items':{'type':'object',
    'properties':{'type':{'const':'voice'},'text':{'type':'string','minLength':1,'maxLength':MAX_VOICE_CHARS},
        'instruct':{'type':'string','minLength':3,'maxLength':500},'language':{'type':'string','enum':list(LANGUAGES)}},
    'required':['type','text','instruct','language'],'additionalProperties':False}}},'required':['requests'],'additionalProperties':False}


def asks_for_voice(text):
    text=text.casefold()
    noun=r'\b(?:sprachnachricht\w*|sprachmemo\w*|sprechmemo\w*|stimmnachricht\w*|audio(?:nachricht\w*|memo\w*)?|voice\s+(?:note\w*|message\w*|memo\w*)|spoken\s+(?:reply|message)|speech)\b'
    if re.search(r'\b(?:kein\w*|ohne|no|without)\s+(?:eine?\s+)?'+noun,text):return False
    if re.search(r"\b(?:nicht\s+vorlesen|(?:don['’]?t|do not)\s+(?:send|record|create|generate)\b|(?:don['’]?t|do not)\s+read\b.{0,80}\baloud)",text):return False
    if re.search(r'\bnicht\s+(?:laut\s+)?vor\b',text):return False
    if re.match(r'\s*(?:wie\s+(?:kann|erstellt|erstelle)|how\s+(?:do|can|to)|was\s+ist|what\s+is)\b',text):return False
    if re.search(r'\b(?:lies|lese|lesen)\b.{0,140}\bvor\b|\bread\b.{0,140}\b(?:aloud|out loud)\b',text):return True
    verb=r'\b(?:schick\w*|send\w*|antworte\w*|antwort\w*|erstell\w*|erzeug\w*|mach\w*|möchte|will|sag\w*|sprich|spreche|send|reply|answer|record|create|generate|make|want|say|speak)\b'
    return bool(re.search(noun,text) and (re.search(verb,text) or re.search(r'\b(?:bitte|please)\b',text)))


def voice_request(text):
    text=re.sub(r'\A\s*<think>.*?</think>\s*','',text,count=1,flags=re.S)
    text=re.sub(r'^```(?:json)?\s*|\s*```$','',text.strip(),flags=re.I)
    value=json.loads(text)
    if not isinstance(value,dict) or set(value)!={'requests'} or not isinstance(value['requests'],list) or len(value['requests'])>1:
        raise ValueError('Ungültige Sprachanfrage.')
    for item in value['requests']:
        if not isinstance(item,dict) or set(item)!={'type','text','instruct','language'} or item['type']!='voice':raise ValueError('Nur Sprachnachrichten sind freigegeben.')
        if not isinstance(item['text'],str) or not 1<=len(item['text'].strip())<=MAX_VOICE_CHARS:raise ValueError('Sprachnachrichten bleiben kurz: höchstens 280 Zeichen und 30 Sekunden.')
        if len(item['text'].split())>MAX_VOICE_WORDS or len(re.findall(r'[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]',item['text']))>100:raise ValueError('Bitte eine kürzere Sprachnachricht formulieren (höchstens 30 Sekunden).')
        if not isinstance(item['instruct'],str) or not 3<=len(item['instruct'].strip())<=500:raise ValueError('Ungültige Sprechweise.')
        if item['language'] not in LANGUAGES:raise ValueError('Diese Sprache wird von Qwen TTS nicht unterstützt.')
    return value['requests']


def contact(identity):
    from app.voice_contacts import contacts
    item=next((row for row in contacts() if row['id']==identity),None)
    if not item or item['mode'] not in ('preset','clone'):raise ValueError('Bitte ein vorhandenes Sprecherprofil wählen.')
    return item


def settings(data,defaults,models):
    result={'voice_enabled':data.get('voice_enabled') is True,'voice_contact':data.get('voice_contact') or None,
        'voice_model':data.get('voice_model') or defaults.get('speech')}
    if result['voice_enabled']:
        contact(result['voice_contact'])
        if not result['voice_model']:raise ValueError('Bitte ein lokales TTS-Modell wählen.')
        spec=models.spec('speech',result['voice_model'])
        if spec.get('adapter') not in (None,'qwen_tts','app.models.adapters:qwen_tts'):raise ValueError('Sprachnachrichten verwenden Qwen TTS.')
        if not models.engine('speech',result['voice_model']).installed():raise ValueError('Bitte Qwen TTS zuerst installieren.')
    return result


def request_for_contact(identity,script,root):
    item=contact(identity)
    request={key:script[key] for key in ('text','instruct','language')}
    request['max_duration']=MAX_VOICE_SECONDS
    request.update(mode=item['mode'],speaker=item.get('speaker') or 'Ryan',contact_id=item['id'],contact_name=item['name'],
        instruct_applied=item['mode']=='preset')
    if item['mode']=='clone':
        profile=item['profile']
        if not re.fullmatch('[a-f0-9]{32}',str(profile)):raise ValueError('Ungültiges Sprecherprofil.')
        path=(Path(root)/'inference/TTS/voices'/(profile+'.wav')).resolve()
        if path.parent!=(Path(root)/'inference/TTS/voices').resolve() or not path.is_file():raise ValueError('Die Referenzaufnahme fehlt.')
        request.update(reference=str(path),reference_text=item['config']['transcript'],profile_id=profile,profile_name=item['name'])
    return request


def dialogue_content(message):
    """Completed spoken words remain part of subsequent dialogue and story memory."""
    voice_only=message.get('voice_only') or any(r.get('type')=='voice' for r in message.get('requests',[]))
    text='' if voice_only else message.get('content','')
    notes=[r['text'][:1200] for r in message.get('requests',[]) if r.get('type')=='voice' and r.get('status')=='complete' and isinstance(r.get('text'),str)]
    return text+('\n\n[Spoken voice note]\n'+'\n'.join(notes) if notes else '')
