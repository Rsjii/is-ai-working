"""Run the same clinic and SQLite checks as Playwright."""
import runpy
from pathlib import Path

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parents[1] / "playwright-form" / "system.py"), run_name="__main__")
