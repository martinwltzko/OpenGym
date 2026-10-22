"""OpenGym's only whitelisted Comfy nodes: images stay in RAM, never in temp files."""
import base64
import io

import numpy as np
import torch
from PIL import Image


class MemoryImage:
    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'data': ('STRING', {})}}

    RETURN_TYPES = ('IMAGE',)
    FUNCTION = 'load'
    CATEGORY = 'OpenGym'

    def load(self, data):
        if len(data) > 45_000_000:
            raise ValueError('Reference image exceeds the size limit.')
        with Image.open(io.BytesIO(base64.b64decode(data, validate=True))) as image:
            pixels = np.array(image.convert('RGB')).astype(np.float32) / 255.0
        return (torch.from_numpy(pixels).unsqueeze(0),)


class MemoryResult:
    @classmethod
    def INPUT_TYPES(cls):
        return {'required': {'images': ('IMAGE',)}}

    RETURN_TYPES = ()
    FUNCTION = 'save'
    OUTPUT_NODE = True
    CATEGORY = 'OpenGym'

    def save(self, images):
        buffer = io.BytesIO()
        pixels = np.clip(255.0 * images[0].cpu().numpy(), 0, 255).astype(np.uint8)
        Image.fromarray(pixels).save(buffer, format='PNG')
        return {'ui': {'opengym_images': [base64.b64encode(buffer.getvalue()).decode('ascii')]}}


NODE_CLASS_MAPPINGS = {'OpenGymMemoryImage': MemoryImage, 'OpenGymMemoryResult': MemoryResult}
