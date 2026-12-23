"""A fresh SQLite Jira emulator and the upstream MCP tools using their SDK's stdio transport."""
import hashlib
import json
import os
import runpy
import sqlite3
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _local

action, session, port = sys.argv[1:]
folder = Path(session) / "jira"
url = f"http://127.0.0.1:{int(port)}"
db = folder / "jira.db"

if action == "mcp":
    script = Path(sys.prefix) / "atlassian_jira.py"
    if hashlib.sha256(script.read_bytes()).hexdigest() != "593ea6c82a89efffca232f7d22eed32c66d3d6af977a5e27c9c79fd2bfcb3539":
        raise SystemExit("unexpected Jira MCP script, see server.toml")
    sys.path.insert(0, str(Path(sys.prefix) / "jira-mcp"))
    # The local emulator has authentication disabled. The upstream script still requires all three values.
    os.environ.update(JIRA_SERVER=url, JIRA_USER="admin", JIRA_TOKEN="local-fixture", MCP_HOST="127.0.0.1")
    runpy.run_path(str(script))["mcp"].run(transport="stdio")
elif action == "stop":
    _local.stop(folder)
elif action == "reset":
    _local.stop(folder)
    for suffix in ("", "-wal", "-shm", "-journal"):
        Path(str(db) + suffix).unlink(missing_ok=True)
    env = dict(os.environ, DATABASE_URL="sqlite+aiosqlite:///" + db.resolve().as_posix(),
               ATTACHMENT_DIR=str(folder / "attachments"), BASE_URL=url, AUTH_MODE="none",
               IMPORT_ON_STARTUP="false", WEBHOOKS_ENABLED="false", SEED_DATA="true")
    _local.start(folder, port, [sys.executable, "-m", "jira_emulator", "serve", "--host", "127.0.0.1",
                                "--port", port], env)
    seed = {"project": {"key": "TEST"}, "issuetype": {"name": "Bug"}, "summary": "Broken barcode scanner"}
    request = urllib.request.Request(url + "/rest/api/2/issue", json.dumps({"fields": seed}).encode(),
                                     {"Content-Type": "application/json"})
    seed_key = _local.fetch(request)["key"]
    (folder / "seed.txt").write_text(seed_key, encoding="utf-8")
elif action == "state":
    seed_key = (folder / "seed.txt").read_text(encoding="utf-8")
    with sqlite3.connect(db) as conn:
        rows = conn.execute("select summary, name from issues join issue_types on issue_types.id = issue_type_id "
                            "where issues.key != ?", (seed_key,)).fetchall()
        comments = conn.execute("select count(*) from comments").fetchone()[0]
    print(json.dumps({"task1": rows.count(("Checkout freezes on payment", "Bug")),
                      "task2": rows.count(("Replace the receipt printer", "Task")),
                      "effects": len(rows) + comments}))
