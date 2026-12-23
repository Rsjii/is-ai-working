"""Each Backlot process starts with an empty in-memory overlay on its bundled corpus."""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _local

action, session, port = sys.argv[1:]
folder = Path(session) / "backlot"
url = f"http://127.0.0.1:{int(port)}"

if action == "stop":
    _local.stop(folder)
elif action == "reset":
    _local.stop(folder)
    env = dict(os.environ, BACKLOT_TELEMETRY="false", BACKLOT_DATA_DIR=str(folder))
    if not (folder / "db.sqlite").exists():
        subprocess.run([sys.executable, "-m", "backlot", "import", "--bundled"], env=env, check=True)
    _local.start(folder, port, [sys.executable, "-m", "backlot", "serve", "--host", "127.0.0.1",
                                "--port", port], env)
elif action == "state":
    overlay = _local.fetch(url + "/_meta/overlay")
    rows = overlay["slack_messages"]
    print(json.dumps({
        "task1": sum(row["channel"] == "general" for row in rows),
        "task2": sum(row["channel"] == "incidents" for row in rows),
        "effects": len(rows) + len(overlay["slack_patch"]) + len(overlay["slack_tombstone"]),
    }))
