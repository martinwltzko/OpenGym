"""Compatibility import for the shared gallery."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import gallery as _module
sys.modules[__name__] = _module
