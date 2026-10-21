"""The application is movable as one OpenWeights directory."""
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
APPLICATION = PROJECT / "app"
INFERENCE = PROJECT / "inference"
MOSS = INFERENCE / "MOSS"
IMAGE = INFERENCE / "Qwen-Image"
CHAT = INFERENCE / "LLM"
VOICE = INFERENCE / "TTS"
OUTPUTS = PROJECT / "outputs"
