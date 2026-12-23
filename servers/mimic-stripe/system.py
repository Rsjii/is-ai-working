"""Reset Mimic's in-memory store by starting a fresh adapter and count its refund records."""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _local

action, session, port = sys.argv[1:4]
folder = Path(session) / "mimic"
url = f"http://127.0.0.1:{int(port)}"

if action == "stop":
    _local.stop(folder)
elif action == "reset":
    _local.stop(folder)
    directory = Path(sys.argv[4])
    package = directory / "node_modules/@mimicai/adapter-stripe/package.json"
    if json.loads(package.read_text(encoding="utf-8"))["version"] != "0.13.0":
        raise SystemExit("install the pinned Stripe adapter in server.toml")
    _local.start(folder, port, ["node", str(Path(__file__).with_name("shop.mjs")), port, str(directory)], os.environ)
elif action == "state":
    endpoint = url + "/v1/refunds?limit=100"
    page = _local.fetch(endpoint)
    rows = page["data"]
    while page["has_more"]:
        page = _local.fetch(endpoint + "&starting_after=" + rows[-1]["id"])
        rows.extend(page["data"])
    counts = {"effects": len(rows)}
    for task, charge in (("task1", "ch_shop1001"), ("task2", "ch_shop1002")):
        matches = [row for row in rows if row["charge"] == charge]
        counts[task] = len(matches)
        parent = _local.fetch(url + "/v1/charges/" + charge)
        counts[task + "_cents"] = parent["amount_refunded"]
    print(json.dumps(counts))
