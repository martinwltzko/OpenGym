"""Compatibility launcher. The application source lives in ../app/."""
import runpy
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if __name__ == "__main__":
    runpy.run_module("app.backend", run_name="__main__")
