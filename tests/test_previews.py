"""Exact preview identity and access control using isolated synthetic frames only."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.jobs import StudioJobs


class PreviewIdentity(unittest.TestCase):
    def test_each_frame_is_unique_bounded_and_tied_to_its_original_job(self):
        with tempfile.TemporaryDirectory() as temporary:
            jobs=StudioJobs(Path(temporary)/'jobs.json')
            jobs.state.update(id='first-job',phase='running')
            jobs._preview('first-job','first-image-step-5.jpg',5,50)
            first=jobs.state['preview']['revision']
            jobs._preview('first-job','second-image-step-5.jpg',5,50)
            second=jobs.state['preview']['revision']
            self.assertNotEqual(first,second)
            self.assertEqual(jobs.preview_frame(first)['image_path'],'first-image-step-5.jpg')
            jobs.state.update(id='second-job',phase='running')
            jobs._preview('second-job','third-image.jpg',5,50)
            self.assertEqual(jobs.preview_frame(first)['job_id'],'first-job')
            self.assertEqual(jobs.preview_frame()['image_path'],'third-image.jpg')
            changed=jobs.preview_frame(first);changed['image_path']='mutated'
            self.assertEqual(jobs.preview_frame(first)['image_path'],'first-image-step-5.jpg')
            for step in range(70):jobs._preview('second-job',str(step),step,70)
            self.assertEqual(len(jobs.preview_frames),64)
            self.assertIsNone(jobs.preview_frame(first))
            self.assertIsNone(jobs.preview_frame('unknown'))

    def test_http_serves_exact_revision_and_checks_its_own_job_privacy(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from app import api
        from app.privacy import get_vault
        from test_privacy import credentials
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);jobs=StudioJobs(root/'jobs.json')
            folder=root/'inference/MOSS/cache/live-previews/synthetic';folder.mkdir(parents=True)
            first=folder/'first.jpg';first.write_bytes(b'first-synthetic-frame')
            second=folder/'second.jpg';second.write_bytes(b'second-synthetic-frame')
            jobs.state.update(id='first-job',phase='running');jobs._preview('first-job',first,5,50)
            revision=jobs.state['preview']['revision']
            jobs.state.update(id='second-job',phase='running');jobs._preview('second-job',second,5,50)
            studio=SimpleNamespace(jobs=jobs)
            with patch.object(api,'ROOT',root/'inference/MOSS'),patch.object(api,'OUTPUTS',root/'outputs'),patch('app.resources.ResourceMonitor',return_value=SimpleNamespace(snapshot=lambda:{})):
                application=FastAPI();application.include_router(api.router(studio))
                with TestClient(application) as browser:
                    self.assertEqual(browser.get('/opengym/preview',params={'v':revision}).content,first.read_bytes())
                    self.assertEqual(browser.get('/opengym/preview').content,second.read_bytes())
                    self.assertEqual(browser.get('/opengym/preview?v=missing').status_code,404)
                    scope='space:'+'a'*32;_,config,_=credentials(scope)
                    vault=get_vault(root);vault.create(scope,config);vault.register_job('first-job',scope)
                    self.assertEqual(browser.get('/opengym/preview',params={'v':revision}).status_code,423)
                    self.assertEqual(browser.get('/opengym/preview').content,second.read_bytes())


if __name__=='__main__':unittest.main()
