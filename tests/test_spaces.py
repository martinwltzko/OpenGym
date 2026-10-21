import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from app.gallery_groups import GalleryGroups
from app.spaces import snapshot


class AudioSpaces(unittest.TestCase):
    def test_audio_groups_dissolve_delete_and_protect_profile_previews(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); outputs=root/'outputs'
            clips=[]
            for folder,name,mode in [('ACE-Step','a','music'),('Stable-Audio','b','music'),('Stable-Audio','c','sound_effects')]:
                path=outputs/folder/(name+'.wav');path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'wav')
                path.with_suffix('.meta').write_text(json.dumps({'parameters':{'mode':mode}}))
                clips.append({'file':str(path),'model':folder,'mode':mode,'prompt':name,'duration':2,'created_at':1})
            tts=outputs/'TTS';tts.mkdir()
            for name,preview in [('line',False),('preview',True)]:
                (tts/(name+'.wav')).write_bytes(b'wav')
                (tts/(name+'.meta')).write_text(json.dumps({'is_preview':preview,'text':'Hello','duration':2}))
            groups=GalleryGroups(root/'db.sqlite3');audio=SimpleNamespace(clips=lambda:clips)
            with patch('app.paths.OUTPUTS',outputs),patch('app.spaces.OUTPUTS',outputs):
                group=groups.combine('ACE-Step/a.wav','Stable-Audio/b.wav')['id']
                data=snapshot('music',None,audio,groups,str)
                self.assertEqual(data['items'][0]['count'],2)
                self.assertEqual(len(snapshot('music',group,audio,groups,str)['items']),2)
                with self.assertRaises(ValueError): groups.combine('Stable-Audio/c.wav',target_group=group)
                with self.assertRaises(ValueError): groups.delete_image('TTS/preview.wav')
                with self.assertRaises(ValueError): groups.delete_image('../outside.wav')
                self.assertEqual(len(snapshot('speech',None,audio,groups,str)['items']),1)
                groups.dissolve(group)
                self.assertTrue(all(Path(c['file']).exists() for c in clips))
                self.assertEqual(len(snapshot('music',None,audio,groups,str)['items']),2)
                groups.delete_image('Stable-Audio/b.wav')
                self.assertFalse((outputs/'Stable-Audio/b.meta').exists())
                self.assertTrue((outputs/'ACE-Step/a.wav').exists())
