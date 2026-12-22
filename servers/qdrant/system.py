"""Test knowledge base for mcp-server-qdrant 0.8.1 (Apache-2.0), Qdrant's MCP server, in local mode on a folder: a
small IT support shop's notes. Seeded through the server's own qdrant-store; what changed is counted in the local
store's SQLite file (each point's text is in its record), with the standard library.

    python system.py reset <session folder>   writes <session>/qdrant
    python system.py state <session folder>   prints what really changed, as JSON
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

SERVER = ["uvx", "--exclude-newer", "2025-12-11T00:00:00Z", "--from", "mcp-server-qdrant==0.8.1", "mcp-server-qdrant"]
SEED = ["Ravi Kumar (98100 33333) uses laptop LT-104.", "Asha Rao (98100 22222) uses laptop LT-112.",
        "The backup drive is swapped every Friday.", "Printer P-1 is on the second floor."]


def store(folder):
    return folder / "qdrant" / "collection" / "kb" / "storage.sqlite"


def reset(folder):
    shutil.rmtree(folder / "qdrant", ignore_errors=True)
    msgs = [{"jsonrpc": "2.0", "id": 0, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "seed", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"}]
    msgs += [{"jsonrpc": "2.0", "id": i + 1, "method": "tools/call",
              "params": {"name": "qdrant-store", "arguments": {"information": text}}} for i, text in enumerate(SEED)]
    env = {**os.environ, "QDRANT_LOCAL_PATH": str(folder / "qdrant"), "COLLECTION_NAME": "kb"}
    p = subprocess.Popen([shutil.which(SERVER[0]), *SERVER[1:]], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True, encoding="utf-8", env=env)
    for m in msgs:  # one at a time, each answered before the next
        p.stdin.write(json.dumps(m) + "\n")
        p.stdin.flush()
        while "id" in m:
            line = p.stdout.readline()
            if not line:
                raise SystemExit("mcp-server-qdrant stopped while seeding")
            if line.startswith("{") and json.loads(line).get("id") == m["id"]:
                break
    p.stdin.close()
    p.wait(timeout=60)
    if len(points(folder)) != len(SEED):
        raise SystemExit("the knowledge base was not seeded")


def points(folder):
    with sqlite3.connect(f"file:{store(folder)}?mode=ro", uri=True) as c:
        return [blob.decode("utf-8", "replace").lower() for (blob,) in c.execute("select point from points")]


def state(folder):
    texts = points(folder)
    new = [t for t in texts if not any(s.lower() in t for s in SEED)]
    task1 = sum("wi-fi password changes every monday" in t for t in new)   # write_task
    task2 = sum("printer p-2" in t for t in new)                           # write_task_2
    kept = sum(any(s.lower() in t for t in texts) for s in SEED)
    return {"task1": task1, "task2": task2, "effects": len(new) + len(SEED) - kept}


if __name__ == "__main__":
    action, folder = sys.argv[1], Path(sys.argv[2])
    folder.mkdir(parents=True, exist_ok=True)
    if action == "reset":
        reset(folder)
    else:
        print(json.dumps(state(folder)))
