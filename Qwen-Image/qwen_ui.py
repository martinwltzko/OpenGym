"""Compatibility import for the optional standalone editor."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.legacy_qwen_ui import add_editor
