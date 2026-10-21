"""OpenGym application. Model packages supply private runtimes and inference adapters."""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
for name in ("MOSS", "LLM", "Qwen-Image"):
    path = str(PROJECT_ROOT / 'inference' / name)
    if path not in sys.path:
        sys.path.append(path)
