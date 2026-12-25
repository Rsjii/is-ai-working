"""One change, one lost reply: what is in the database? Local containers and test data only. No model: this script
sends the tool calls itself and counts the records.

A: the same call is sent twice (an agent's retry).
B: one call, and a relay between the MCP server and Redis lets the write through but loses the reply.

Needs Docker, uv and Node:
  docker run -d --name iaw-live-redis -p 127.0.0.1:16379:6379 redis:8
  docker run -d --name iaw-live-mongo -p 127.0.0.1:17017:27017 mongo:8
  python run.py pinned    redis-py 6.4.0, the version in the server's lock file
  python run.py latest    the version uvx installs
  python run.py fixed     both, with the client's own retries off
  python run.py mongo
"""
import json, os, shutil, socket, subprocess, sys, threading, time
from pathlib import Path
RUNS, LOG = 5, []
KEEP = ("PATH", "PATHEXT", "SYSTEMROOT", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "COMSPEC", "PROGRAMFILES", "HOMEDRIVE", "HOMEPATH")

class Mcp:
    def __init__(self, cmd, env):
        cmd = [shutil.which(cmd[0]) or cmd[0], *cmd[1:]]
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(Path(__file__).with_name("stderr.log"), "ab"), env={k: os.environ[k] for k in KEEP if k in os.environ} | env)
        self.n = 0
        self.info = self.ask("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "live-check", "version": "1"}})["result"]["serverInfo"]
        self.say({"jsonrpc": "2.0", "method": "notifications/initialized"})
    def say(self, m): self.p.stdin.write((json.dumps(m) + "\n").encode()); self.p.stdin.flush()
    def ask(self, method, params):
        self.n += 1; self.say({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params})
        while line := self.p.stdout.readline():
            try: m = json.loads(line)
            except ValueError: continue
            if m.get("id") == self.n and "method" not in m: return m
        raise RuntimeError("server closed")
    def call(self, tool, args):
        r = self.ask("tools/call", {"name": tool, "arguments": args}); x = r.get("result", {})
        return {"isError": x.get("isError"), "text": (x.get("content") or [{}])[0].get("text", str(r.get("error")))[:220]}
    def close(self): subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.p.pid)], capture_output=True)

class Relay:
    """TCP relay to Redis. While lose > 0, a command holding `word` reaches Redis, Redis answers, and the answer is thrown away."""
    def __init__(self, port, to, word): self.to, self.word, self.lose, self.hold, self.seen = to, word, 0, False, 0; self.s = socket.create_server(("127.0.0.1", port)); threading.Thread(target=self.run, daemon=True).start()
    def run(self):
        while True: threading.Thread(target=self.one, args=(self.s.accept()[0],), daemon=True).start()
    def one(self, c):
        r = socket.create_connection(("127.0.0.1", self.to))
        try:
            while d := c.recv(65536):
                hit = self.word in d.upper(); self.seen += hit; r.sendall(d); a = r.recv(65536)
                if hit and self.lose > 0:
                    self.lose -= 1
                    if self.hold: time.sleep(12)
                    break
                c.sendall(a)
        except OSError: pass
        finally: c.close(); r.close()

def rcli(*a): return subprocess.run(["docker", "exec", "iaw-live-redis", "redis-cli", *a], capture_output=True, text=True).stdout.strip()
def mongo(js): return subprocess.run(["docker", "exec", "iaw-live-mongo", "mongosh", "--quiet", "shop", "--eval", js], capture_output=True, text=True).stdout.strip()
def note(server, version, case, counts, replies):
    LOG.append(dict(server=server, version=version, case=case, counts=counts, replies=replies)); print(f"{server} {version} | {case} | {counts} | {replies[-1]}", flush=True)

def redis(pin, fixed=False):
    relay = Relay(16380 if pin else 16381, 16379, b"XADD")
    m = Mcp(["uvx", "--from", "redis-mcp-server==0.5.1", *(["--with", f"redis=={pin}"] if pin else []), *(["python", str(Path(__file__).with_name("no_resend.py"))] if fixed else ["redis-mcp-server"]), "--host", "127.0.0.1", "--port", "16380" if pin else "16381"], {})
    v = f"redis-mcp-server 0.5.1, redis-py {pin or '8.2.1'}" + (", client retries off" if fixed else "")
    def rep(case, tool, args, sends, count, prep=None, lose=0, hold=False, runs=RUNS):
        c, t = [], []
        for _ in range(runs):
            rcli("FLUSHALL"); prep and prep(); relay.lose, relay.hold, relay.seen = lose, hold, 0
            for _ in range(sends): t.append(m.call(tool, args))
            c.append(count()); relay.lose = 0
        note("redis", v, case, c, t)
    x = {"key": "orders", "fields": {"id": "1042", "refund": "49"}}
    n = lambda: int(rcli("XLEN", "orders"))
    if pin and not fixed:
        rep("A xadd sent twice: entries", "xadd", x, 2, n)
        rep("A lpush sent twice: items", "lpush", {"name": "queue", "value": "refund 1042"}, 2, lambda: int(rcli("LLEN", "queue")))
        rep("A json_del $.items[0] sent twice: items left of 3", "json_del", {"name": "cart", "path": "$.items[0]"}, 2, lambda: rcli("JSON.GET", "cart", "$.items"), lambda: rcli("JSON.SET", "cart", "$", '{"items":["a","b","c"]}'))
    rep("B xadd sent once, first reply lost (connection dropped): entries", "xadd", x, 1, n, lose=1)
    rep("B xadd sent once, every reply lost (connection dropped): entries", "xadd", x, 1, n, lose=99, runs=RUNS if pin else 2)
    if pin and not fixed: rep("B xadd sent once, first reply held past the 10 s timeout: entries", "xadd", x, 1, n, lose=1, hold=True, runs=2)
    m.close()

def mongodb():
    m = Mcp(["npx", "-y", "mongodb-mcp-server@3.6.0"], {"MDB_MCP_CONNECTION_STRING": "mongodb://127.0.0.1:17017/?directConnection=true", "MDB_MCP_TELEMETRY": "disabled", "DO_NOT_TRACK": "1"})
    for case, doc in (("A insert-many sent twice, no _id: documents", {"order": 1042, "refund": 49}), ("A insert-many sent twice, own _id: documents", {"_id": "refund-1042", "order": 1042, "refund": 49})):
        c, t = [], []
        for _ in range(RUNS):
            mongo("db.refunds.drop()")
            for _ in range(2): t.append(m.call("insert-many", {"connectionId": "preconfigured", "database": "shop", "collection": "refunds", "documents": [doc]}))
            c.append(int(mongo("db.refunds.countDocuments({})")))
        note("mongodb", "mongodb-mcp-server 3.6.0", case, c, t)
    m.close()

if __name__ == "__main__":
    jobs = {"fixed": lambda: (redis("6.4.0", True), redis(None, True)), "pinned": lambda: redis("6.4.0"), "latest": lambda: redis(None), "mongo": mongodb}
    try: jobs[sys.argv[1]]()
    except Exception as e: print("FAILED", repr(e), flush=True); LOG.append({"failed": repr(e)})
    Path(__file__).with_name("logs").joinpath(f"{sys.argv[1]}.json").write_text(json.dumps(LOG, indent=1), "utf-8")
    os._exit(0)
