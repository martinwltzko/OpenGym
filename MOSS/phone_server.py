"""Compatibility import for the application server routes."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import server_routes as _module
sys.modules[__name__] = _module
