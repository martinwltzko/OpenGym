import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from app.gallery_groups import GalleryGroups


class GalleryFolders(unittest.TestCase):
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
