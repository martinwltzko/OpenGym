"""Remote folder navigation lists directories, preserves Unicode, and rejects invalid paths."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.project_browser import directories


class ProjectBrowser(unittest.TestCase):
    def test_navigation_and_hidden_folders(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            (root/'Projekt mit Umlaut Ã¤').mkdir();(root/'alpha').mkdir();(root/'.hidden').mkdir()
            (root/'secret.txt').write_text('This file must never be listed.')
            data=directories(str(root))
            self.assertEqual([p['name'] for p in data['entries']],['alpha','Projekt mit Umlaut Ã¤'])
            self.assertEqual(data['parent'],str(root.parent))
            self.assertEqual(data['ancestors'][-1]['path'],str(root))
            self.assertEqual(directories(data['entries'][1]['path'])['entries'],[])
            self.assertIn('.hidden',[p['name'] for p in directories(str(root),True)['entries']])
            with self.assertRaises(ValueError):directories(str(root/'secret.txt'))
            with self.assertRaises(ValueError):directories(str(root/'missing'))
        self.assertTrue(directories()['drives'])
        with self.assertRaises(ValueError):directories('../relative')

    def test_permission_failure_is_actionable(self):
        with tempfile.TemporaryDirectory() as directory,patch('app.project_browser.os.scandir',side_effect=PermissionError):
            with self.assertRaisesRegex(ValueError,'keinen Zugriff'):directories(directory)
