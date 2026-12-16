"""The only module that imports concrete model engines."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def moss(spec):
    return MossAdapter(spec)


class MossAdapter:
    def __init__(self, spec):
        from moss_engine import MossEngine
        self.engine = MossEngine()
        self.model_path = str(ROOT / spec["settings"]["weights"])

    def installed(self):
        from gradio_app import is_model_bundle
        return is_model_bundle(Path(self.model_path))

    @staticmethod
    def validate(request):
        import torch
        from gradio_app import GenerationConfig
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA ist nicht verfügbar. NVIDIA-Treiber und inference/MOSS/diagnose.py prüfen.")
        GenerationConfig(**request).validate()

    def generate(self, request, progress, preview=None):
        from gradio_app import GenerationConfig
        return self.engine.generate(self.model_path, GenerationConfig(**request), progress, preview=preview)

    def generate_owned(self, request, progress, preview=None, owner=None):
        from gradio_app import GenerationConfig
        return self.engine.generate(self.model_path, GenerationConfig(**request), progress, preview=preview,owner=owner)

    def generate_staged(self, request, progress, owner):
        from gradio_app import GenerationConfig
        return self.engine.generate(self.model_path, GenerationConfig(**request), progress, owner=owner, staged=True)

    def generate_temporary(self, request, progress, owner):
        import base64
        from gradio_app import GenerationConfig
        images,metadata,message=self.engine.generate(self.model_path,GenerationConfig(**request),progress,owner=owner,temporary=True)
        return [base64.b64decode(raw,validate=True) for raw in images],metadata,message

    def unload(self):
        return self.engine.unload()


def qwen_image(spec):
    sys.path.insert(0, str(ROOT / "inference" / "Qwen-Image"))
    from qwen_backend import Editor
    return Editor(**spec.get("settings", {}))


def llama_cpp(spec):
    sys.path.insert(0, str(ROOT / "inference" / "LLM"))
    from llm_engine import LlmEngine
    return LlmEngine(**spec.get("settings", {}))


def resident_text(spec):
    sys.path.insert(0, str(ROOT / "inference" / "LLM"))
    from app.models.resident_text import ResidentTextEngine
    return ResidentTextEngine(**spec.get("settings", {}))


def colibri(spec):
    from app.models.colibri import ColibriEngine
    return ColibriEngine(**spec.get('settings',{}))


def qwen_tts(spec):
    from inference.TTS.engine import VoiceEngine
    return VoiceEngine(**spec.get("settings", {}))


def audio(spec):
    from app.models.audio_engine import AudioEngine
    return AudioEngine(spec)
