"""Keep the Qwen engine, models, uploads, caches and results in this folder."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT.parent / "outputs" / "Qwen-Image"


def configure(offline=True):
    for key, relative in {
        "HF_HOME": "cache/huggingface", "HF_HUB_CACHE": "cache/huggingface/hub",
        "TORCH_HOME": "cache/torch", "CUDA_CACHE_PATH": "cache/cuda",
        "TORCH_EXTENSIONS_DIR": "cache/torch/extensions",
        "TORCHINDUCTOR_CACHE_DIR": "cache/torch/inductor", "TRITON_CACHE_DIR": "cache/triton",
        "GRADIO_TEMP_DIR": "cache/gradio", "XDG_CACHE_HOME": "cache",
        "MPLCONFIGDIR": "cache/matplotlib", "TEMP": "cache/temp", "TMP": "cache/temp",
        "UV_CACHE_DIR": "cache/uv", "UV_PYTHON_INSTALL_DIR": "runtime",
    }.items():
        directory = ROOT / relative
        directory.mkdir(parents=True, exist_ok=True)
        os.environ[key] = str(directory)
    os.environ.update(HF_HUB_DISABLE_TELEMETRY="1", HF_HUB_DISABLE_IMPLICIT_TOKEN="1",
                      HF_HUB_DISABLE_XET="1", GRADIO_ANALYTICS_ENABLED="False",
                      DO_NOT_TRACK="1", PYTHONNOUSERSITE="1", TOKENIZERS_PARALLELISM="false")
    for key in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE"):
        if offline:
            os.environ[key] = "1"
        else:
            os.environ.pop(key, None)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for relative in ("inputs", "logs", "models", "tools", "source"):
        (ROOT / relative).mkdir(exist_ok=True)


def python_executable():
    return next(p / "python.exe" for p in sorted((ROOT / "runtime").glob("cpython-3.12.*-windows-x86_64-none"), reverse=True)
                if not p.is_symlink() and (p / "python.exe").exists())
