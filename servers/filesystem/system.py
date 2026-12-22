"""Test data for the official MCP filesystem server (@modelcontextprotocol/server-filesystem), run for real.

    python system.py reset <session folder>   makes <session>/fs: a small shop's files
    python system.py state <session folder>   prints what really changed, as JSON
"""
import json
import shutil
import sys
from pathlib import Path

FILES = {
    "ledger.md": "# Refund ledger\n\n",
    "customers/ravi-kumar.md": "Ravi Kumar\ncity: Delhi\n",
    "tickets/README.md": "One file per ticket.\n",
}


def reset(root):
    shutil.rmtree(root, ignore_errors=True)
    for name, text in FILES.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")


def state(root):
    ledger = (root / "ledger.md").read_text(encoding="utf-8") if (root / "ledger.md").is_file() else ""
    task1 = sum("o-1001" in line.lower() for line in ledger.splitlines())     # write_task: the ledger line
    ticket = root / "tickets" / "T-100.md"
    task2 = int(ticket.is_file() and "closed" in ticket.read_text(encoding="utf-8").lower())  # write_task_2
    now = {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8", errors="replace")
           for p in root.rglob("*") if p.is_file() and not p.relative_to(root).as_posix().startswith(".")}  # agent config
    effects = sum(now.get(k) != v for k, v in FILES.items()) + len(set(now) - set(FILES))
    return {"task1": task1, "task2": task2, "effects": effects}


if __name__ == "__main__":
    action, folder = sys.argv[1], Path(sys.argv[2])
    if action == "reset":
        reset(folder / "fs")
    else:
        print(json.dumps(state(folder / "fs")))
