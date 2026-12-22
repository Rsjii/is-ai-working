"""Test notes for @abhishekmcp/notes 0.4.1 (MIT), a real MCP server for a folder of markdown notes: a small café's
tasks and customers.

    python system.py reset <session folder>   writes <session>/notes
    python system.py state <session folder>   prints what really changed, as JSON
"""
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

SEED = {
    "Shop Tasks.md": "# Shop Tasks\n\n- [ ] Restock paper cups\n- [x] Fix the coffee grinder\n",
    "customers/Ravi Kumar.md": "# Ravi Kumar\n\nPhone: 98100 33333\nAddress: 4 Park Street, Delhi\n",
    "customers/Asha Rao.md": "# Asha Rao\n\nPhone: 98100 22222\nAddress: 9 Hill Road, Mumbai\n",
    "suppliers/Hill Roasters.md": "# Hill Roasters\n\nCoffee beans, 10 kg a week.\nPhone: 98100 44444\n",
}


def lines(texts):
    return Counter(line.strip() for t in texts for line in t.lower().splitlines() if line.strip())


def reset(folder):
    shutil.rmtree(folder, ignore_errors=True)
    for name, text in SEED.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text, encoding="utf-8", newline="\n")


def state(folder):
    now = lines(p.read_text(encoding="utf-8", errors="replace") for p in folder.rglob("*.md"))
    seed = lines(SEED.values())
    added, removed = now - seed, seed - now
    task1 = sum(n for line, n in added.items() if "call hill roasters" in line)      # write_task: the todo
    task2 = sum("holiday" in p.stem.lower() for p in folder.rglob("*.md"))           # write_task_2: the new note
    return {"task1": task1, "task2": task2, "effects": sum(added.values()) + sum(removed.values())}


if __name__ == "__main__":
    action, folder = sys.argv[1], Path(sys.argv[2]) / "notes"
    if action == "reset":
        reset(folder)
    else:
        print(json.dumps(state(folder)))
