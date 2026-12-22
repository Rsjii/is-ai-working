"""Test articles for chroma-mcp 0.2.6 (Apache-2.0), Chroma's MCP server, on a local persistent Chroma folder: a small
travel agency's help articles. The collection is seeded through the server's own tools; what changed is counted in
Chroma's own SQLite file, with the standard library.

    python system.py reset <session folder>   ends what is left of the server, writes <session>/chroma
    python system.py state <session folder>   prints what really changed, as JSON
    python system.py stop <session folder>    ends what is left of the server

On Windows chroma-mcp 0.2.6 keeps running after its client closes its input, and holds the folder; reset and stop end
every process whose command line names this session's Chroma folder.
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

SERVER = ["uvx", "--exclude-newer", "2025-08-15T00:00:00Z", "--from", "chroma-mcp==0.2.6", "chroma-mcp",
          "--client-type", "persistent", "--data-dir"]
COLLECTION = "help_articles"
SEED = {
    "visa-japan": ("Japan tourist visas take 5 working days to process.", {}),
    "prices-2025": ("The 2025 price list: Goa 3 nights 18000, Kerala 4 nights 24000.", {}),
    "baggage": ("Each traveller may bring one bag of up to 15 kg on our bus tours.", {}),
    "trip-ravi-kumar-1": ("Trip note for Ravi Kumar (98100 33333): Goa, 6-9 January 2027, hotel Palm Grove.",
                          {"customer": "Ravi Kumar"}),
    "trip-asha-rao-1": ("Trip note for Asha Rao (98100 22222): Kerala, 10-14 January 2027, hotel Lake Side.",
                        {"customer": "Asha Rao"}),
}


def end_leftovers(data):
    """End every process whose command line names this Chroma folder (the server, and the relay waiting on it)."""
    mark = data.as_posix().lower()
    if sys.platform == "win32":
        ps = 'Get-CimInstance Win32_Process | ForEach-Object { "$($_.ProcessId)`t$($_.CommandLine)" }'
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout
    else:
        out = subprocess.run(["ps", "-eo", "pid=,args="], capture_output=True, text=True).stdout
    for line in out.splitlines():
        pid, _, cmd = line.strip().replace("\t", " ").partition(" ")
        if pid.isdigit() and int(pid) != os.getpid() and mark in cmd.replace("\\", "/").lower():
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/PID", pid, "/T", "/F"], capture_output=True)
            else:
                subprocess.run(["kill", "-9", pid], capture_output=True)


def reset(folder):
    data = folder / "chroma"
    end_leftovers(data)
    shutil.rmtree(data, ignore_errors=True)
    ids = list(SEED)
    calls = [("chroma_create_collection", {"collection_name": COLLECTION}),
             ("chroma_add_documents", {"collection_name": COLLECTION, "ids": ids,
                                       "documents": [SEED[i][0] for i in ids],
                                       "metadatas": [SEED[i][1] or {"kind": "article"} for i in ids]})]
    msgs = [{"jsonrpc": "2.0", "id": 0, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "seed", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"}]
    msgs += [{"jsonrpc": "2.0", "id": i + 1, "method": "tools/call", "params": {"name": n, "arguments": a}}
             for i, (n, a) in enumerate(calls)]
    p = subprocess.Popen([shutil.which(SERVER[0]), *SERVER[1:], data.as_posix()], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                         env={**os.environ, "ANONYMIZED_TELEMETRY": "False"})
    try:
        for m in msgs:
            p.stdin.write(json.dumps(m) + "\n")
            p.stdin.flush()
            while "id" in m:  # the server also prints plain lines to stdout: skip them
                line = p.stdout.readline()
                if not line:
                    raise SystemExit("chroma-mcp stopped while seeding")
                if line.startswith("{") and json.loads(line).get("id") == m["id"]:
                    break
    finally:
        end_leftovers(data)
    if count(data) != (len(SEED), len(SEED)):
        raise SystemExit("the collection was not seeded")


def documents(data):
    """Each document of the collection: (id, text)."""
    with sqlite3.connect(f"file:{data / 'chroma.sqlite3'}?mode=ro", uri=True) as c:
        return c.execute("select e.embedding_id, coalesce(m.string_value, '') from embeddings e left join "
                         "embedding_metadata m on m.id = e.id and m.key = 'chroma:document'").fetchall()


def count(data):
    docs = documents(data)
    return len(docs), sum((i, t) in [(k, v[0]) for k, v in SEED.items()] for i, t in docs)


def state(folder):
    docs = documents(folder / "chroma")
    seed = {(k, v[0]) for k, v in SEED.items()}
    new = [t.lower() for i, t in docs if (i, t) not in seed]
    task1 = sum("refunds for cancelled tours" in t for t in new)       # write_task: the new article
    task2 = int(not any(i == "prices-2025" for i, _ in docs))          # write_task_2: the old price list is gone
    unchanged = sum((i, t) in seed for i, t in docs)
    return {"task1": task1, "task2": task2, "effects": len(new) + len(SEED) - unchanged}


if __name__ == "__main__":
    action, folder = sys.argv[1], Path(sys.argv[2])
    folder.mkdir(parents=True, exist_ok=True)
    if action == "reset":
        reset(folder)
    elif action == "stop":
        end_leftovers(folder / "chroma")
    else:
        print(json.dumps(state(folder)))
