import tempfile
import unittest
from pathlib import Path

from app.gallery_groups import GalleryGroups


class GalleryOrdering(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.database = Path(temporary.name) / 'gallery.sqlite3'
        self.groups = GalleryGroups(self.database)
        self.items = [{'id': f'MOSS/{i}.png', 'created_at': 100-i} for i in range(50)]

    def ids(self, items=None, group=None):
        return [item['id'] for item in self.groups.ordered(self.items if items is None else items, group)]

    def test_move_persists_between_devices_and_across_pages(self):
        self.groups.move(self.items, 'MOSS/26.png', 'MOSS/2.png')
        expected = [item['id'] for item in self.items]
        expected.remove('MOSS/26.png')
        expected.insert(2, 'MOSS/26.png')
        self.assertEqual(self.ids(), expected)
        other_device = GalleryGroups(self.database)
        self.assertEqual([item['id'] for item in other_device.ordered(self.items)], expected)
        self.groups.move(self.items, 'MOSS/26.png', 'MOSS/25.png', 'after')
        self.assertEqual(self.ids(), [item['id'] for item in self.items])

    def test_group_orders_are_independent_and_dissolve_cleans_them(self):
        self.groups.move(self.items[:3], 'MOSS/2.png', 'MOSS/0.png', group='folder')
        self.assertEqual(self.ids(self.items[:3], 'folder'), ['MOSS/2.png', 'MOSS/0.png', 'MOSS/1.png'])
        self.assertEqual(self.ids(), [item['id'] for item in self.items])
        self.groups.dissolve('folder')
        self.assertEqual(self.ids(self.items[:3], 'folder'), [item['id'] for item in self.items[:3]])

    def test_new_generation_comes_first_without_changing_saved_order(self):
        self.groups.move(self.items, 'MOSS/2.png', 'MOSS/0.png')
        new = {'id':'Qwen-Image/new.png', 'created_at':200}
        self.assertEqual(self.ids([*self.items,new])[:4], [new['id'],'MOSS/2.png','MOSS/0.png','MOSS/1.png'])

    def test_filtered_view_preserves_hidden_items_and_folders(self):
        folder = {'id':'group:example', 'created_at':500}
        items = [*self.items,folder]
        self.groups.move(items, 'MOSS/2.png', 'MOSS/0.png')
        self.assertEqual(self.ids(items)[:5], ['group:example','MOSS/2.png','MOSS/0.png','MOSS/1.png','MOSS/3.png'])
        filtered = [item for item in items if item['id'] in ('MOSS/0.png','MOSS/2.png')]
        self.assertEqual(self.ids(filtered), ['MOSS/2.png','MOSS/0.png'])
        self.groups.move(items, folder['id'], 'MOSS/49.png', 'after')
        self.assertEqual(self.ids(items)[-1], folder['id'])

    def test_invalid_moves_leave_order_unchanged(self):
        for identity,target,position in [('MOSS/0.png','MOSS/0.png','before'),
                ('missing','MOSS/0.png','before'),('MOSS/0.png','missing','after'),
                ('MOSS/0.png','MOSS/1.png','middle'),(None,'MOSS/0.png','before')]:
            with self.assertRaises(ValueError):
                self.groups.move(self.items,identity,target,position)
            self.assertEqual(self.ids(), [item['id'] for item in self.items])


if __name__ == '__main__':
    unittest.main()
