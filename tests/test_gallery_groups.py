import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from app.gallery_groups import GalleryGroups


class GalleryFolders(unittest.TestCase):
    def test_chat_images_share_one_group_and_manual_changes_survive_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);groups=GalleryGroups(root/'gallery.sqlite3')
            paths={name:root/name for name in ['a.png','b.png','c.png','d.png','e.png']}
            for path in paths.values():path.write_bytes(b'image')
            with patch.object(groups,'validate_image',side_effect=lambda name:paths[name]):
                scope='chat:'+'a'*32
                first=groups.assign_chat(scope,'Die Bibliothek','a.png')
                self.assertEqual(groups.assign_chat(scope,'Die Bibliothek','b.png'),first)
                other=groups.assign_chat('roleplay:'+'b'*32,'Anderes Gespräch','c.png')
                self.assertNotEqual(other,first)
                self.assertEqual(next(g for g in groups.snapshot() if g['id']==first)['images'],['a.png','b.png'])
                groups.rename(first,'Mein Album')
                groups.assign_chat(scope,'Neuer Chat-Titel','d.png')
                self.assertEqual(next(g for g in groups.snapshot() if g['id']==first)['name'],'Mein Album')
                groups.dissolve(first)
                # Backfilling after a restart must not recreate a group the user dissolved.
                groups.assign_chat(scope,'Neuer Chat-Titel','a.png')
                self.assertEqual(len(groups.snapshot()),1)
                replacement=groups.assign_chat(scope,'Neuer Chat-Titel','e.png')
                self.assertNotEqual(replacement,first)
                self.assertEqual(next(g for g in groups.snapshot() if g['id']==replacement)['images'],['e.png'])
                self.assertTrue(all(path.exists() for path in paths.values()))

    def test_groups_move_dissolve_and_delete_only_selected_image(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            paths={}
            for name in ('MOSS/a.png','Qwen-Image/b.png','MOSS/c.png','MOSS/d.png'):
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(b'image');path.with_suffix('.meta').write_text('{}')
                paths[name]=path
            groups=GalleryGroups(root/'gallery.sqlite3')
            with patch.object(groups,'validate_image',side_effect=lambda name:paths[name]):
                first=groups.combine('MOSS/a.png','Qwen-Image/b.png')['id']
                second=groups.combine('MOSS/c.png','MOSS/d.png')['id']
                groups.combine('MOSS/a.png',target_group=second)
                self.assertEqual(len(next(g for g in groups.snapshot() if g['id']==second)['images']),3)
                groups.rename(second,'Meine Gruppe')
                groups.dissolve(second)
                self.assertTrue(all(p.exists() for p in paths.values()))
                groups.delete_image('Qwen-Image/b.png')
                self.assertFalse(paths['Qwen-Image/b.png'].exists())
                self.assertFalse(paths['Qwen-Image/b.png'].with_suffix('.meta').exists())
                self.assertEqual(groups.snapshot(),[])
                self.assertTrue(paths['MOSS/a.png'].exists())


if __name__=='__main__':unittest.main()
