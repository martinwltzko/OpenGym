import tempfile
import unittest
from pathlib import Path
from app.privacy import get_vault
from app.privacy.media import tag_media_urls


class PrivateMediaUrls(unittest.TestCase):
    def test_current_scope_is_added_without_changing_content_or_external_urls(self):
        with tempfile.TemporaryDirectory() as temporary:
            vault=get_vault(Path(temporary));scope='space:'+'a'*32
            for relative in ('Qwen/fixture.png','plugins/roleplay/fixture.meta'):
                vault.register_file(vault.root/'outputs'/relative,scope)
            source={'content':'/api/media/Qwen/fixture.png','requests':[
                {'url':'/api/media/Qwen/fixture.png?v=123','meta_url':'/api/media/plugins/roleplay/fixture.meta'},
                {'url':'https://example.com/api/media/Qwen/fixture.png'},
                {'url':'/api/media/Qwen/unprotected.png?private=old&download=true'}]}
            result=tag_media_urls(source,vault)
            self.assertEqual(source['requests'][0]['url'],'/api/media/Qwen/fixture.png?v=123')
            self.assertEqual(result['content'],source['content'])
            self.assertIn('private=space%3A',result['requests'][0]['url'])
            self.assertIn('v=123',result['requests'][0]['url'])
            self.assertIn('private=space%3A',result['requests'][0]['meta_url'])
            self.assertEqual(result['requests'][1],source['requests'][1])
            self.assertEqual(result['requests'][2]['url'],'/api/media/Qwen/unprotected.png?download=true')
