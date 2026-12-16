"""Media belonging to temporary chats lives only in the server's memory."""
import json
import re
import threading


class TemporaryMedia:
    def __init__(self):
        self.lock = threading.RLock()
        self.items = {}

    @staticmethod
    def validate(identity, name):
        if not re.fullmatch('[0-9a-f]{32}', identity) or not re.fullmatch(r'[0-9a-f]{32}\.(?:png|wav|meta)', name):
            raise KeyError('Temporary media unavailable')

    def put(self, identity, token, raw, extension, metadata):
        name = token + '.' + extension
        self.validate(identity, name)
        if extension not in ('png', 'wav') or not isinstance(raw, bytes) or not raw:
            raise ValueError('Invalid temporary media')
        mime = 'image/png' if extension == 'png' else 'audio/wav'
        with self.lock:
            self.items[identity, name] = (raw, mime)
            self.items[identity, token + '.meta'] = (json.dumps(metadata, ensure_ascii=False).encode('utf-8'), 'application/json')
        prefix = '/api/chat/temporary-media/' + identity + '/' + token
        return {'url': prefix + '.' + extension, 'meta_url': prefix + '.meta', 'temporary': True}

    def get(self, identity, name):
        self.validate(identity, name)
        with self.lock:
            return self.items[identity, name]

    def remove(self, identity):
        with self.lock:
            for key in list(self.items):
                if key[0] == identity:
                    del self.items[key]
