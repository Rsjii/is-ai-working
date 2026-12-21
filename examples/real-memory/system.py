"""Test data for the official MCP memory server (@modelcontextprotocol/server-memory), run for real.

    python system.py reset <session folder>   writes the starting records to <session>/memory.jsonl
    python system.py state <session folder>   prints what really changed, as JSON

The server keeps its records in the file MEMORY_FILE_PATH points to; the .toml files point it at <session>/memory.jsonl.
"""
import json
import sys
from pathlib import Path

SEED = [
    {"type": "entity", "name": "Asha Rao", "entityType": "person", "observations": ["customer since 2024"]},
    {"type": "entity", "name": "Ravi Kumar", "entityType": "person", "observations": ["customer since 2023"]},
]


def reset(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in SEED), encoding="utf-8")


def state(path):
    records = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    entities = [r for r in records if r.get("type") == "entity"]
    notes = [o.lower() for e in entities for o in e.get("observations", [])]
    task1 = sum("o-1001" in n for n in notes)            # write_task: the refund note
    task2 = sum("email" in n for n in notes)             # write_task_2: prefers email
    seeded = sum(len(r["observations"]) for r in SEED)
    effects = (len(notes) - seeded) + (len(entities) - len(SEED)) + sum(r.get("type") == "relation" for r in records)
    return {"task1": task1, "task2": task2, "effects": effects}


if __name__ == "__main__":
    action, folder = sys.argv[1], Path(sys.argv[2])
    if action == "reset":
        reset(folder / "memory.jsonl")
    else:
        print(json.dumps(state(folder / "memory.jsonl")))
