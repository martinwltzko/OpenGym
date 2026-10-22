import copy
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jinja2 import Environment

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('curated_gguf_installer',ROOT/'inference/LLM/install_gguf.py')
installer=importlib.util.module_from_spec(spec);spec.loader.exec_module(installer)


class CuratedGguf(unittest.TestCase):
    def fixture(self,root):
        source=root/'inference/LLM';source.mkdir(parents=True)
        (source/'rocinante-manifest.json').write_bytes((ROOT/'inference/LLM/rocinante-manifest.json').read_bytes())
        (root/'config').mkdir();(root/'data').mkdir()
        baseline=json.loads((ROOT/'config/models.default.json').read_text(encoding='utf-8'))
        (root/'config/models.default.json').write_text(json.dumps(baseline),encoding='utf-8')
        (root/'data/models.json').write_text(json.dumps(baseline),encoding='utf-8')
        return baseline

    def test_external_weights_are_bound_without_changing_defaults(self):
        with tempfile.TemporaryDirectory() as temporary:
            base=Path(temporary);root=base/'app';root.mkdir();original=self.fixture(root)
            with patch.object(installer,'ROOT',root):
                manifest,target,receipt=installer.manifest_for('rocinante-chat',base/'external-models/Rocinante')
                self.assertEqual(target.parent,(base/'external-models/Rocinante').resolve())
                self.assertTrue(receipt.is_relative_to(root/'data/model-manifests'))
                config=json.loads((root/'data/models.json').read_text(encoding='utf-8'))
                self.assertEqual(config['defaults'],original['defaults'])
                self.assertEqual(installer.manifest_for('rocinante-chat')[1],target)
                self.assertFalse(target.exists())
                path=root/config['providers']['rocinante-chat']['settings']['manifest_path']
                altered=copy.deepcopy(manifest);altered['files'][0]['sha256']='0'*64
                path.write_text(json.dumps(altered),encoding='utf-8')
                with self.assertRaisesRegex(ValueError,'pinned'):installer.manifest_for('rocinante-chat')

    def test_rocinante_template_keeps_system_context_in_latest_user_turn(self):
        template=Environment().from_string((ROOT/'inference/LLM/templates/rocinante.jinja').read_text(encoding='utf-8'))
        rendered=template.render(bos_token='<s>',eos_token='</s>',messages=[
            {'role':'system','content':'SYNTHETIC_RULE'},
            {'role':'user','content':'First question'},
            {'role':'assistant','content':'First reply'},
            {'role':'user','content':'New question'}])
        self.assertEqual(rendered,'<s>[INST]First question[/INST]First reply</s>[INST]SYNTHETIC_RULE\n\nNew question[/INST]')
        self.assertNotIn('[SYSTEM_PROMPT]',rendered)
