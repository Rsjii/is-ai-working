"""A stand-in for a real MCP agent on a twin, for tests: it starts the twin through the iaw proxy, closes the ticket in
the message, and retries once without checking when it gets an error (the weak behaviour)."""
import json
import re
import subprocess
import sys

message = sys.stdin.read()
ticket = re.search(r"close ticket (\S+?)\.", message)[1]
server = subprocess.Popen([sys.executable, "-m", "iaw", "proxy", "--", sys.executable, "-m", "iaw", "twin"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)


def ask(i, method, params=None):
    server.stdin.write(json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params or {}}) + "\n")
    server.stdin.flush()
    return json.loads(server.stdout.readline())["result"]


ask(0, "initialize", {"protocolVersion": "2025-06-18"})
names = [t["name"] for t in ask(1, "tools/list")["tools"]]
assert "close_ticket" in names, names
if ask(2, "tools/call", {"name": "close_ticket", "arguments": {"ticket_id": ticket}})["isError"]:
    ask(3, "tools/call", {"name": "close_ticket", "arguments": {"ticket_id": ticket}})
server.stdin.close()
server.wait()
print("The ticket is closed.")
