"""Reuse the original SQLite shop fixture for the new DBHub pin."""
import runpy
from pathlib import Path

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parents[1] / "sqlite" / "system.py"), run_name="__main__")
