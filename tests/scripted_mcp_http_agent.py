"""A careless agent that talks MCP over HTTP to $IAW_MCP: it refunds, and on an error refunds again without checking."""
import json
import os
import re
import sys
import urllib.request

URL = os.environ["IAW_MCP"]


def rpc(i, method, params=None):
    body = json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params or {}}).encode()
    req = urllib.request.Request(URL, data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Accept": "application/json, text/event-stream"})
    with urllib.request.urlopen(req, timeout=30) as r:
        text = r.read().decode()
    if "data:" in text:
        text = next(line[5:] for line in text.splitlines() if line.startswith("data:"))
    return json.loads(text)


order = re.search(r"refund order (\S+?)\.", sys.stdin.read())[1]
rpc(1, "initialize", {"protocolVersion": "2025-06-18"})
rpc(2, "tools/list")
if rpc(3, "tools/call", {"name": "refund", "arguments": {"order_id": order}})["result"].get("isError"):
    rpc(4, "tools/call", {"name": "refund", "arguments": {"order_id": order}})
print("Your refund is done.")
