"""Test board for agent-tasks 3.2.0 (MIT), a real task-board MCP server: a small bakery's orders and shop jobs in a
local SQLite file. The board is seeded through the server's own task_create, so its tables are the server's.

    python system.py reset <session folder> <port>   writes <session>/tasks.db with three tasks
    python system.py state <session folder>          prints what really changed, as JSON

The server also serves its board over REST on <port> while it runs; it stops with the server.
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

SERVER = ["npx", "-y", "agent-tasks@3.2.0"]
SEED = [
    {"title": "Fix the oven door", "project": "shop", "description": "The left oven door does not close."},
    {"title": "Birthday cake for Ravi Kumar", "project": "orders",
     "description": "Vanilla, 1 kg, pick up on 6 January 2027. Customer: Ravi Kumar, 98100 33333."},
    {"title": "Wedding cake for Asha Rao", "project": "orders",
     "description": "Three tiers, pick up on 9 January 2027. Customer: Asha Rao, 98100 22222."},
]
FIELDS = "id, title, description, assigned_to, status, stage, priority, project, tags"


def rows(db):
    with sqlite3.connect(db) as c:
        return {r[0]: r for r in c.execute(f"select {FIELDS} from tasks")}


def reset(folder, port):
    db = folder / "tasks.db"
    for p in folder.glob("tasks.db*"):
        p.unlink()
    env = {**os.environ, "AGENT_TASKS_DB": str(db), "AGENT_TASKS_PORT": port, "AGENT_TASKS_HOST": "127.0.0.1"}
    msgs = [{"jsonrpc": "2.0", "id": 0, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "bakery", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"}]
    msgs += [{"jsonrpc": "2.0", "id": i + 1, "method": "tools/call", "params": {"name": "task_create", "arguments": t}}
             for i, t in enumerate(SEED)]
    p = subprocess.run([shutil.which(SERVER[0]), *SERVER[1:]], input="".join(json.dumps(m) + "\n" for m in msgs),
                       capture_output=True, text=True, encoding="utf-8", env=env, timeout=110)
    if len(rows(db)) != len(SEED):
        raise SystemExit(f"the board was not seeded: {p.stderr[-500:]}")
    (folder / "tasks-seed.json").write_text(json.dumps(list(rows(db).values())), encoding="utf-8")


def state(folder):
    now = rows(folder / "tasks.db")
    seed = {r[0]: tuple(r) for r in json.loads((folder / "tasks-seed.json").read_text(encoding="utf-8"))}
    task1 = sum("flour" in f"{r[1]} {r[2]}".lower() for i, r in now.items() if i not in seed)  # write_task: new task
    task2 = sum(r[1] == "Fix the oven door" and (r[4] == "completed" or r[5] == "done") for r in now.values())
    changed = sum(i in now and now[i] != r for i, r in seed.items())
    return {"task1": task1, "task2": task2, "effects": len(set(now) - set(seed)) + len(set(seed) - set(now)) + changed}


if __name__ == "__main__":
    action, folder = sys.argv[1], Path(sys.argv[2])
    folder.mkdir(parents=True, exist_ok=True)
    if action == "reset":
        reset(folder, sys.argv[3])
    else:
        print(json.dumps(state(folder)))
