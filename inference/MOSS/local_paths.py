"""Keep all application state beside this file, including third-party caches."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODEL_DIR = ROOT.parents[1] / "models" / "MOSS"
OUTPUT_DIR = ROOT.parents[1] / "outputs" / "MOSS"


def configure(offline=True):
    paths = {
        "HF_HOME": "cache/huggingface",
        "HF_HUB_CACHE": "cache/huggingface/hub",
        "HF_MODULES_CACHE": "cache/huggingface/modules",
        "HF_XET_CACHE": "cache/huggingface/xet",
        "TORCH_HOME": "cache/torch",
        "CUDA_CACHE_PATH": "cache/cuda",
        "TORCH_EXTENSIONS_DIR": "cache/torch/extensions",
        "TORCHINDUCTOR_CACHE_DIR": "cache/torch/inductor",
        "TRITON_CACHE_DIR": "cache/triton",
        "GRADIO_TEMP_DIR": "cache/gradio",
        "XDG_CACHE_HOME": "cache",
        "MPLCONFIGDIR": "cache/matplotlib",
        "TEMP": "cache/temp",
        "TMP": "cache/temp",
        "UV_CACHE_DIR": "cache/uv",
        "UV_PYTHON_INSTALL_DIR": "runtime",
    }
    for name, relative in paths.items():
        path = ROOT / relative
        path.mkdir(parents=True, exist_ok=True)
        os.environ[name] = str(path)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (ROOT / "logs").mkdir(exist_ok=True)
    os.environ.update({
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1",
        "HF_HUB_DISABLE_SYMLINKS_WARNING": "1",
        "HF_XET_CHUNK_CACHE_SIZE_BYTES": "0",
        "HF_XET_NUM_CONCURRENT_RANGE_GETS": "4",
        "GRADIO_ANALYTICS_ENABLED": "False",
        "DO_NOT_TRACK": "1",
        "TOKENIZERS_PARALLELISM": "false",
        "PYTHONNOUSERSITE": "1",
    })
    if offline:
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
    else:
        os.environ.pop("HF_HUB_OFFLINE", None)
        os.environ.pop("TRANSFORMERS_OFFLINE", None)
    os.chdir(ROOT)
