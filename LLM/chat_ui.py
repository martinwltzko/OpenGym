"""Compatibility import for the optional Gradio interface."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.legacy_chat_ui import add_chat
