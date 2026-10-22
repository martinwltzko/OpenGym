"""Sequential local image batches, independent of model and web-server startup."""
import copy
import json
import math
import uuid
from datetime import datetime
from pathlib import Path

from app.gallery_groups import GalleryGroups

MAX_BATCH_IMAGES = 100


def batch_size(value):
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        raise ValueError('Bitte eine ganze Bildanzahl zwischen 1 und 100 wählen.') from None
    if isinstance(value, bool) or not math.isfinite(number) or not number.is_integer() or not 1 <= number <= MAX_BATCH_IMAGES:
        raise ValueError('Bitte eine ganze Bildanzahl zwischen 1 und 100 wählen.')
    return int(number)


class ImageGenerationBatch:
    def __init__(self, engine, config, count, label, prepare, root):
        self.engine, self.config, self.count = engine, copy.deepcopy(config), batch_size(count)
        self.label, self.prepare, self.root = label, prepare, Path(root).resolve()
        self.identity = uuid.uuid4().hex
        self.title = f'{label} · {datetime.now():%d.%m.%Y %H:%M}'
        self.groups = GalleryGroups(self.root / 'data/opengym.sqlite3')
        self.items = [{'id': str(index), 'label': f'Bild {index+1}/{self.count}', 'status': 'queued',
                       'seed': (self.config['seed'] + index) % 2**32} for index in range(self.count)] if self.count > 1 else []

    def record(self, paths, job_id, index):
        """Only outputs of this inference call can enter its persistent Spaces group."""
        if len(paths) != 1:
            raise ValueError('Das Bildmodell muss pro Batch-Schritt genau ein Bild erzeugen.')
        path = Path(paths[0]).resolve()
        outputs = self.root / 'outputs'
        if not path.is_relative_to(outputs) or not path.is_file():
            raise ValueError('Ungültige Bildausgabe.')
        asset = path.relative_to(outputs).as_posix()
        if path.suffix != '.png' or path.parent not in (outputs / 'MOSS', outputs / 'Qwen-Image'):
            raise ValueError('Ungültige Bildausgabe.')
        sidecar = path.with_suffix('.meta')
        metadata = json.loads(sidecar.read_text(encoding='utf-8'))
        metadata['generation_batch'] = {'id': self.identity, 'index': index, 'count': self.count}
        metadata['job_id'] = job_id
        temporary = sidecar.with_suffix('.meta.tmp')
        temporary.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        temporary.replace(sidecar)
        if self.count > 1:
            self.groups.assign_batch('image-generation', self.identity, self.title, asset)
        return '/api/media/' + asset

    def __call__(self, context):
        context.report(0, desc='Releasing chat model from memory…')
        self.prepare(self.engine)
        images, downloads = [], []
        for index in range(self.count):
            context.check()
            if self.items:
                context.item(str(index), status='running')

            def report(value, desc='Working…', **_):
                if isinstance(value, (tuple, list)):
                    fraction = .1 + .8 * value[0] / max(1, value[1])
                else:
                    fraction = {'Loading model': .01, 'Encoding prompt': .05, 'Decoding image': .92,
                                'Saving images and parameters': .98, 'Complete': 1.0}.get(desc)
                    if fraction is None:
                        fraction = float(value)
                context.report((index + max(0, min(1, fraction))) / self.count,
                               desc=f'Image {index+1}/{self.count} · {desc}')

            try:
                paths, metadata, message = self.engine.generate(
                    dict(self.config, seed=(self.config['seed'] + index) % 2**32), report, preview=context.preview)
                url = self.record(paths, context.job_id, index)
                images.extend(paths)
                downloads.extend([*paths, metadata])
                context.publish(self.label, images, downloads, message, self.config['seed'])
                if self.items:
                    context.item(str(index), status='completed', url=url)
            except Exception:
                if self.items and not context.cancelled.is_set():
                    context.item(str(index), status='failed')
                raise
