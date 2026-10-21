"""Adapter contracts. Engines are cheap to construct and must not load weights there.

Factories receive a provider spec from data/models.json. Inference is admitted by
StudioJobs; a context reports progress and raises on cancellation. unload() must
stop all owned work and be safe to call repeatedly. Paths remain workspace-local.
"""
from typing import Protocol


class Lifecycle(Protocol):
    def unload(self): ...


class AudioProvider(Lifecycle, Protocol):
    def installed(self) -> bool: ...
    def generate(self, request: dict, context) -> dict:
        """Return {files: [WAV path, .meta path]} after atomic publication."""
        ...


class ChatProvider(Lifecycle, Protocol):
    model_name: str
    model_label: str
    settings: dict
    url: str
    api_key: str
    def installed(self) -> bool: ...
    def download_status(self) -> str: ...
    def ensure(self, context): ...
    def generate(self, messages, max_tokens, temperature, context, update): ...


class ImageProvider(Lifecycle, Protocol):
    def installed(self) -> bool: ...
    def validate(self, request: dict): ...
    def generate(self, request: dict, progress, preview=None): ...


class ImageEditProvider(Lifecycle, Protocol):
    def edit(self, sources, prompt, resolution, steps, seed, progress, preview=None): ...


class SpeechProvider(Lifecycle, Protocol):
    def installed(self) -> bool: ...
    def generate(self, request: dict, context) -> dict: ...
