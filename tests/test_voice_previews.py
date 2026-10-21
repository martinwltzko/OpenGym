import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from app.voice_previews import VoicePreviews


class PreviewCache(unittest.TestCase):
    def test_old_reference_fingerprint_is_never_reused(self):
        with tempfile.TemporaryDirectory() as directory:
            outputs=Path(directory);(outputs/'TTS').mkdir()
            contacts=[{'id':'preset-Ryan','mode':'preset','fingerprint':'preset:Ryan'},
                {'id':'clone','mode':'clone','fingerprint':'new-reference'}]
            for name,identity,fingerprint,language in [('valid','clone','new-reference','English'),
                ('stale','clone','old-reference','German'),('preset','preset-Ryan',None,'German')]:
                path=outputs/'TTS'/(name+'.meta')
                path.write_text(json.dumps({'is_preview':True,'contact_id':identity,'preview_fingerprint':fingerprint,
                    'language':language,'duration':3,'text':'sample'}))
                path.with_suffix('.wav').write_bytes(b'wave')
            with patch('app.voice_previews.OUTPUTS',outputs):
                cached=VoicePreviews.catalog(contacts)
            self.assertEqual(set(cached['clone']),{'English'})
            self.assertEqual(set(cached['preset-Ryan']),{'German'})

    def test_prepare_generates_only_missing_allowed_languages(self):
        with tempfile.TemporaryDirectory() as directory:
            contact={'id':'preset-Ryan','name':'Ryan','mode':'preset','speaker':'Ryan','fingerprint':'preset:Ryan',
                'languages':['Deutsch','Englisch','Japanisch']}
            captured={}
            def generate(request,context):captured.update(request);return {'clips':[]}
            def start(model,prompt,seed,work,cleanup,kind):
                self.assertEqual(kind,'audio')
                work(SimpleNamespace(publish=lambda *args:None));return {'id':'test'}
            studio=SimpleNamespace(voice=SimpleNamespace(generate=generate,unload=lambda:None),release_models=lambda:None,
                jobs=SimpleNamespace(when_idle=lambda action:action(),start=start))
            with patch('app.voice_previews.contacts',return_value=[contact]),patch.object(VoicePreviews,'catalog',return_value={'preset-Ryan':{'German':{}}}):
                result=VoicePreviews(studio).prepare('preset-Ryan')
            self.assertEqual(result['missing'],2)
            self.assertEqual({r['language'] for r in captured['preview_items']},{'English','Japanese'})
            self.assertTrue(all(r['preview_fingerprint']=='preset:Ryan' for r in captured['preview_items']))


if __name__=='__main__':unittest.main()
