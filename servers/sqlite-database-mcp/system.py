"""Reset and count the shop database fixture shared by the two SQLite servers."""

import runpy
from pathlib import Path


if __name__ == "__main__":
    fixture = Path(__file__).resolve().parents[1] / "sqlite" / "system.py"
    runpy.run_path(str(fixture), run_name="__main__")