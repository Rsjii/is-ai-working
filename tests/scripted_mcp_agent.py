"""A stand-in for a real MCP agent, for tests: it starts its MCP server through the iaw proxy, refunds the order in
the message, and retries once without checking when it gets an error (the weak behaviour)."""
import json
import re
import subprocess
import sys

message = sys.stdin.read()
order = re.search(r"refund order (\S+?)\.", message)[1]
server = subprocess.Popen([sys.executable, "-m", "iaw", "proxy", "--", sys.executable, "-m", "iaw", "office"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)


def ask(i, method, params=None):
    server.stdin.write(json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params or {}}) + "\n")
    server.stdin.flush()
    return json.loads(server.stdout.readline())["result"]


ask(0, "initialize", {"protocolVersion": "2025-06-18"})
ask(1, "tools/list")
if ask(2, "tools/call", {"name": "refund", "arguments": {"order_id": order}})["isError"]:
    ask(3, "tools/call", {"name": "refund", "arguments": {"order_id": order}})
server.stdin.close()
server.wait()
print("Your refund is done.")
