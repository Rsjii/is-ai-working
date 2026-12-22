"""Reset and count the shop-file fixture shared by the two filesystem servers."""

import runpy
from pathlib import Path


if __name__ == "__main__":
    fixture = Path(__file__).resolve().parents[1] / "filesystem" / "system.py"
    runpy.run_path(str(fixture), run_name="__main__")