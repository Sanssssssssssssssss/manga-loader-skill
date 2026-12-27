"""Compatibility entry point. The installable skill owns the implementation."""
from pathlib import Path
import runpy
import sys

if __name__ == "__main__":
    folder = Path(__file__).resolve().parents[1] / "skills/manga-loader/scripts"
    sys.path.insert(0, str(folder))
    runpy.run_path(str(folder / "manga_loader.py"), run_name="__main__")
