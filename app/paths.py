"""The application is movable as one OpenWeights directory."""
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
APPLICATION = PROJECT / "app"
MOSS = PROJECT / "MOSS"
IMAGE = PROJECT / "Qwen-Image"
CHAT = PROJECT / "LLM"
VOICE = PROJECT / "TTS"
OUTPUTS = PROJECT / "outputs"
