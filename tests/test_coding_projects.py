import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'LLM')]
import app.coding as coding
from app.jobs import StudioJobs


class Projects(unittest.TestCase):
    def test_delete_removes_only_studio_records_even_while_audio_runs(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=root/'source';source.mkdir()
            file=source/'keep.py';file.write_text('print(42)')
            jobs=StudioJobs(root/'job.json')
            with patch.object(coding,'PROJECT',root):
                service=coding.CodingService(jobs,SimpleNamespace(engine=SimpleNamespace(model_name='test')),lambda:None)
                first=service.register('Test',str(source));other=root/'other';other.mkdir()
                second=service.register('Other',str(other))
                service.save({'id':'run','project':first['id'],'created_at':time.time(),'status':'complete','events':[]})
                jobs.state.update(active=True,kind='sound')
                service.delete(first['id'])
                self.assertEqual(file.read_text(),'print(42)')
                self.assertEqual([p['id'] for p in service.projects()],[second['id']])
                with service.store.connect() as db:
                    self.assertEqual(db.execute('SELECT count(*) FROM coding_runs').fetchone()[0],0)
                with self.assertRaises(ValueError): service.delete(first['id'])
                service.active_project=second['id']
                with self.assertRaises(ValueError): service.delete(second['id'])
                self.assertTrue(service.projects())


if __name__=='__main__':unittest.main()
