"""Synthetic cast, encrypted staging, and final-only composition checks."""
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image
from app.model_tasks import ModelTasks
from app.roleplay_setup import characters, scene_characters
from app.staged_images import stage_images


def picture(color):
    stream=io.BytesIO();Image.new('RGB',(2,2),color).save(stream,format='PNG');return stream.getvalue()


class CastAndComposition(unittest.TestCase):
    def test_character_ids_names_and_reference_ownership_are_validated(self):
        previous=[{'id':'a'*32,'name':'Mira','description':'Red hair','reference':{'id':'b'*32,'status':'complete'}}]
        row=characters([dict(previous[0],reference={'id':'c'*32})],previous)[0]
        self.assertEqual(row['reference']['id'],'b'*32)
        self.assertNotIn('reference',characters([dict(previous[0],id='d'*32)],previous)[0])
        for invalid in [[dict(previous[0],id='../outside')],[previous[0],dict(previous[0],id='c'*32)],
                        [dict(previous[0],description='')]]:
            with self.assertRaises(ValueError):characters(invalid,previous)
        self.assertEqual(scene_characters(previous,{'prompt':'Mira\'s key','characters':[]}),[])
        self.assertEqual(len(scene_characters(previous,{'prompt':'Mira at the gate'})),1)

    def test_staging_writes_complete_files_only(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory=Path(temporary)/'internal'
            paths,meta=stage_images([Image.new('RGB',(2,2),'red')],{'prompt':'Fixture'},directory)
            self.assertTrue(Path(paths[0]).read_bytes().startswith(b'\x89PNG'))
            self.assertIn('Fixture',Path(meta).read_text(encoding='utf-8'))
            self.assertEqual(len(list(directory.iterdir())),2)

    def test_scene_publishes_only_final_qwen_image_and_cleans_internal_stage(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);exports=root/'outputs/plugins/roleplay';exports.mkdir(parents=True)
            token='a'*32;scope='roleplay:'+'d'*32;reference_token='b'*32
            portrait=exports/(reference_token+'.png');raw_base,raw_portrait,raw_final=picture('blue'),picture('red'),picture('green')
            portrait.write_bytes(raw_portrait)
            calls=[];stage=root/'inference/MOSS/cache/moss-runs'/token
            def staged(request,progress,owner):
                calls.append('moss');stage.mkdir(parents=True)
                image=stage/'0.png';image.write_bytes(raw_base)
                return [str(image)],str(stage/'parameters.json'),'internal'
            def compose(images,*args,**kwargs):
                calls.append('qwen');self.assertEqual(images,[raw_base,raw_portrait]);return raw_final,{'steps':20}
            moss=SimpleNamespace(installed=lambda:True,validate=lambda config:None,generate_staged=staged,unload=Mock())
            editor=SimpleNamespace(installed=lambda:True,compose=compose,unload=Mock())
            models=SimpleNamespace(engine=lambda role,identity:moss if role=='text_to_image' else editor)
            context=SimpleNamespace(root=root,outputs=exports,id='roleplay',models=models,prepare=lambda engine:None)
            source=root/'outputs/Qwen-Image/final.png';source.parent.mkdir(parents=True)
            def publish(image,model,metadata,owner):
                calls.append('publish');self.assertEqual(image.getpixel((0,0)),(0,128,0))
                self.assertEqual(owner,{'scope':scope,'token':token});source.write_bytes(raw_final)
                return str(source),str(source.with_suffix('.meta'))
            job=SimpleNamespace(check=lambda:None,report=Mock(),publish=Mock(),preview=Mock())
            tasks=ModelTasks(context)
            with patch('app.output_store.publish_image',side_effect=publish),patch.object(tasks,'group_images') as group:
                result=tasks.scene('moss','qwen','Mira at the gate',[{'id':'c'*32,'name':'Mira','description':'Red hair',
                    'reference':{'id':reference_token,'status':'complete'}}],job,token,(scope,'Synthetic scene'))
            self.assertEqual(calls,['moss','qwen','publish']);self.assertFalse(stage.exists())
            self.assertEqual(result['asset'],'Qwen-Image/final.png');self.assertTrue(result['url'].endswith(token+'.png'))
            self.assertEqual((exports/(token+'.png')).read_bytes(),raw_final)
            self.assertEqual(job.publish.call_count,1);job.preview.assert_not_called();group.assert_called_once()
