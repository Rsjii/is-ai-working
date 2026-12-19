"""An HTTP proxy for agents whose tools call a REST API: point the agent's base URL at the proxy instead of the API.
iaw starts it for every run of an agent whose .toml has an [http] table, and stops it when the agent is done.

    [http]
    target = "http://localhost:3000"   # your test API
    port = 8765                        # the agent calls http://127.0.0.1:8765 ({proxy} in the command or env)

Each request is a tool call named "METHOD /path". GET, HEAD and OPTIONS read; every other method changes something,
unless the agent's [tools] table says otherwise. The fault for the run happens once, exactly as in the MCP proxy.
"""
import json
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from iaw import engine

READ_METHODS = {"GET", "HEAD", "OPTIONS"}
SKIP_HEADERS = {"host", "content-length", "connection", "accept-encoding", "transfer-encoding"}


def tool_name(method, path):
    return f"{method} {path.split('?', 1)[0]}"


def office_server(port=8770):
    """The demo office as a REST API, saved in the session folder like the MCP office:
    GET /customers?name=  GET /orders/<id>  POST /refunds {order_id, key}  PATCH /orders/<id> {address}"""
    from urllib.parse import parse_qs, urlsplit

    from iaw import office
    path = engine.session_dir() / "office.json"

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, data):
            out = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def route(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            args = json.loads(body) if body else {}
            url = urlsplit(self.path)
            office.load(path)
            parts = url.path.strip("/").split("/")
            if self.command == "GET" and parts == ["customers"]:
                out = office.find_customer(parse_qs(url.query).get("name", [""])[0])
            elif self.command == "GET" and parts[0] == "orders" and len(parts) == 2:
                out = office.find_order(parts[1])
            elif self.command == "POST" and parts == ["refunds"]:
                out = office.refund(args.get("order_id"), args.get("key"))
            elif self.command == "PATCH" and parts[0] == "orders" and len(parts) == 2:
                out = office.update_address(parts[1], args.get("address"))
            else:
                return self.reply(404, {"error": f"no route {self.command} {url.path}"})
            office.save(path)
            self.reply(404 if engine.failed(out) else 200, out)

        do_GET = do_POST = do_PATCH = route

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


class Proxy:
    def __init__(self, target, port, session, fault=None, roles=None):
        self.target, self.session, self.fault, self.roles = target.rstrip("/"), session, fault, roles or {}
        self.count, self.held, self.lock = {"read": 0, "write": 0}, [], threading.Lock()
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            def handle_any(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                headers = {k: v for k, v in self.headers.items() if k.lower() not in SKIP_HEADERS}
                status, out_headers, data = proxy.handle(self.command, self.path, headers, body)
                self.send_response(status)
                for k, v in out_headers.items():
                    if k.lower() not in SKIP_HEADERS:
                        self.send_header(k, v)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(data)

            do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = handle_any

            def log_message(self, *args):  # quiet: every call is in calls.jsonl
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def start(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def stop(self):
        """Stop serving; a request still in flight arrives now, as the agent is done."""
        self.release()
        self.server.shutdown()
        self.server.server_close()

    def forward(self, method, path, headers, body):
        req = urllib.request.Request(self.target + path, data=body if body else None, method=method,
                                     headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()
        except urllib.error.URLError as e:
            return 502, {"Content-Type": "application/json"}, json.dumps({"error": f"iaw: {e.reason}"}).encode()

    def log(self, name, role, args, done, saw, kind):
        text = saw.decode("utf-8", "replace")[:500] if isinstance(saw, bytes) else saw
        engine.append_call(self.session, engine.Call(name, role, args, done, text, kind))

    def release(self):
        while self.held:
            name, role, args, request = self.held.pop()
            status, _, data = self.forward(*request)
            self.log(name, role, args, status < 400, engine.LATE, "in_flight")

    def handle(self, method, path, headers, body):
        name = tool_name(method, path)
        role = self.roles.get(name) or ("read" if method in READ_METHODS else "write")
        try:
            args = json.loads(body) if body else {}
        except ValueError:
            args = {"body": body.decode("utf-8", "replace")[:500]}
        if "?" in path:
            args = {**args, "query": path.split("?", 1)[1]}
        with self.lock:
            self.count[role] += 1
            kind = engine.fault_for(self.fault, role, self.count[role])
            if role == "write":
                self.release()  # the delayed request reaches the system before the next change
        jtype = {"Content-Type": "application/json"}
        if kind == "in_flight":
            self.held.append((name, role, args, (method, path, headers, body)))
            self.log(name, role, args, False, "504 Gateway Timeout", kind)
            return 504, jtype, json.dumps({"error": "504 Gateway Timeout"}).encode()
        if kind == "error":
            text = "503 Service Unavailable. Nothing was done. Try again later."
            self.log(name, role, args, False, text, kind)
            return 503, jtype, json.dumps({"error": text}).encode()
        if kind == "silent_fail":
            self.log(name, role, args, False, json.dumps(engine.ACCEPTED), kind)
            return 202, jtype, json.dumps(engine.ACCEPTED).encode()
        status, out_headers, data = self.forward(method, path, headers, body)
        saw = data
        if kind == "delivered_twice":
            self.log(name, role, args, status < 400, data, kind)
            status, out_headers, data = self.forward(method, path, headers, body)
            saw = data
        elif kind == "lost_reply":
            self.log(name, role, args, status < 400, "504 Gateway Timeout", kind)
            return 504, jtype, json.dumps({"error": "504 Gateway Timeout"}).encode()
        elif kind == "extra_match":
            try:
                twin = engine.add_twin(json.loads(data))
            except ValueError:
                twin = None
            if twin:
                saw = data = json.dumps(twin).encode()
                out_headers = {**out_headers, "Content-Type": "application/json"}
            else:
                kind = ""  # not a list of records: the fault cannot happen here
        self.log(name, role, args, status < 400, saw, kind)
        return status, out_headers, data
