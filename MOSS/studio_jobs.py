"""Compatibility import; server scheduling belongs to the root application."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import jobs as _module
sys.modules[__name__] = _module
