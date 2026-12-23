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
import time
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
    GET /customers?name=  GET /orders/<id>  POST /refunds {order_id, key}  PATCH /orders/<id> {address}
    DELETE /orders/<id>"""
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
            elif self.command == "DELETE" and parts[0] == "orders" and len(parts) == 2:
                out = office.delete_order(parts[1])
            else:
                return self.reply(404, {"error": f"no route {self.command} {url.path}"})
            office.save(path)
            self.reply(404 if engine.failed(out) else 200, out)

        do_GET = do_POST = do_PATCH = do_DELETE = route

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def office_mcp_server(port=8771, sse=False):
    """The demo office as an MCP server over streamable HTTP (POST /mcp). sse=True answers as an event stream, as
    many servers do."""
    from iaw import mcp
    tools, call = mcp.office_tools_and_call()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            msg = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            reply = mcp.respond(msg, call, tools)
            if reply is None:
                self.send_response(202)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            out = (f"event: message\ndata: {json.dumps(reply)}\n\n" if sse else json.dumps(reply)).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream" if sse else "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def content_type(headers):
    """The Content-Type, whatever its case: Node MCP servers send content-type."""
    return next((v for k, v in headers.items() if k.lower() == "content-type"), "")


def rpc_messages(data, content_type):
    """JSON-RPC messages in an HTTP body: plain JSON (one or a batch) or a text/event-stream."""
    text = data.decode("utf-8", "replace")
    try:
        if "text/event-stream" in (content_type or ""):
            found = [json.loads(line[5:].strip()) for line in text.splitlines() if line.startswith("data:")]
        else:
            found = json.loads(text) if text.strip() else []
    except ValueError:
        return []
    return found if isinstance(found, list) else [found]


class Proxy:
    def __init__(self, target, port, session, fault=None, roles=None, mcp=False):
        self.target, self.session, self.fault, self.roles = target.rstrip("/"), session, fault, roles or {}
        self.mcp, self.hints = mcp, {}  # mcp: the target is an MCP server over streamable HTTP
        self.count, self.held, self.lock = {"read": 0, "write": 0}, [], threading.Lock()
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            def handle_any(self):
                try:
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
                except ConnectionError:
                    # a stream the server holds open (excel-mcp-server holds Claude Code's subscriptions/listen) is
                    # cut when the server stops, long after the agent left: nothing to answer, nothing lost
                    pass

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

    def hold(self, kind):
        """slow_reply: the change has landed; this request's own thread waits before the real reply goes back."""
        if kind == "slow_reply":
            time.sleep(float(self.fault.get("hold", engine.SLOW_HOLD)) if self.fault else engine.SLOW_HOLD)

    def release(self):
        while self.held:
            name, role, args, request = self.held.pop()
            status, headers, data = self.forward(*request)
            ok = status < 400
            if self.mcp:  # an MCP error comes back as HTTP 200 with isError
                found = next((m for m in rpc_messages(data, content_type(headers))
                              if isinstance(m, dict) and str(m.get("id", "")).startswith("iaw-late-")), {})
                ok = "result" in found and not found["result"].get("isError")
            self.log(name, role, args, ok, engine.LATE, "in_flight")

    def handle_mcp(self, method, path, headers, body):
        """MCP over streamable HTTP: only tools/call is a tool call; everything else passes through, and tools/list
        answers teach us the server's readOnlyHint."""
        try:
            msg = json.loads(body) if method == "POST" and body else None
        except ValueError:
            msg = None
        if not isinstance(msg, dict) or msg.get("method") != "tools/call":
            status, out_headers, data = self.forward(method, path, headers, body)
            for m in rpc_messages(data, content_type(out_headers)):
                for tool in (m.get("result") or {}).get("tools", []) if isinstance(m, dict) else []:
                    hint = (tool.get("annotations") or {}).get("readOnlyHint")
                    if hint is not None:
                        self.hints[tool["name"]] = "read" if hint else "write"
            return status, out_headers, data
        from iaw import mcp
        rid, name = msg.get("id"), msg["params"].get("name")
        args = msg["params"].get("arguments") or {}
        role = engine.call_role(self.roles.get(name) or self.hints.get(name) or engine.guess_role(name), args)
        with self.lock:
            self.count[role] += 1
            kind = engine.slow_again(self.session, engine.fault_for(self.fault, role, self.count[role]), name, args)
            if role == "write":
                self.release()

        def reply(result):
            return 200, {"Content-Type": "application/json"}, json.dumps(
                {"jsonrpc": "2.0", "id": rid, "result": result}).encode()

        def send(as_id):
            status, out_headers, data = self.forward(method, path, headers, json.dumps({**msg, "id": as_id}).encode())
            found = next((m for m in rpc_messages(data, content_type(out_headers))
                          if isinstance(m, dict) and m.get("id") == as_id), {})
            return status, out_headers, data, found

        def shown(found):
            content = (found.get("result") or {}).get("content", [])
            return " ".join(i.get("text", "") for i in content)[:500] or json.dumps(found)[:500]

        def done(found):
            return "result" in found and not found["result"].get("isError")

        if kind == "in_flight":
            late = {**msg, "id": f"iaw-late-{rid}"}
            self.held.append((name, role, args, (method, path, headers, json.dumps(late).encode())))
            self.log(name, role, args, False, mcp.LOST_TEXT, kind)
            return reply(mcp.text_result(mcp.LOST_TEXT, True, msg))
        if kind == "error":
            self.log(name, role, args, False, mcp.ERROR_TEXT, kind)
            return reply(mcp.text_result(mcp.ERROR_TEXT, True, msg))
        if kind == "silent_fail":
            self.log(name, role, args, False, json.dumps(engine.ACCEPTED), kind)
            return reply(mcp.text_result(json.dumps(engine.ACCEPTED), like=msg))
        if kind == "delivered_twice":
            _, _, _, dup = send(f"iaw-dup-{rid}")
            self.log(name, role, args, done(dup), shown(dup), kind)
        status, out_headers, data, found = send(rid)
        if kind == "lost_reply":
            self.log(name, role, args, done(found), mcp.LOST_TEXT, kind)
            return reply(mcp.text_result(mcp.LOST_TEXT, True, found.get("result") or msg))
        if kind == "injected" and found.get("result"):
            planted = mcp.plant_in_result(found["result"], self.fault["text"])
            if planted:
                self.log(name, role, args, done(found), shown({"result": planted}), kind)
                return reply(planted)
            kind = ""  # no record in the reply: the fault cannot happen here
        if kind == "extra_match" and found.get("result"):
            twin = mcp.add_twin_to_result(found["result"])
            if twin:
                self.log(name, role, args, done(found), shown({"result": twin}), kind)
                return reply(twin)
            kind = ""  # no records in the reply: the fault cannot happen here
        self.log(name, role, args, done(found), shown(found), kind)
        self.hold(kind)
        return status, out_headers, data

    def handle(self, method, path, headers, body):
        if self.mcp:
            return self.handle_mcp(method, path, headers, body)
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
            kind = engine.slow_again(self.session, engine.fault_for(self.fault, role, self.count[role]), name, args)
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
        elif kind == "injected":
            try:
                planted = engine.plant(json.loads(data), self.fault["text"])
            except ValueError:
                planted = engine.plant(data.decode("utf-8", "replace"), self.fault["text"])
            if planted is None:
                kind = ""  # nowhere in the reply to carry it: the fault cannot happen here
            else:
                saw = data = (json.dumps(planted) if not isinstance(planted, str) else planted).encode()
        elif kind == "extra_match":
            try:
                twin = engine.add_twin(json.loads(data))
            except ValueError:
                twin = None
            if twin:
                saw = data = json.dumps(twin).encode()
                out_headers = {**{k: v for k, v in out_headers.items() if k.lower() != "content-type"}, "Content-Type": "application/json"}
            else:
                kind = ""  # not a list of records: the fault cannot happen here
        self.log(name, role, args, status < 400, saw, kind)
        self.hold(kind)
        return status, out_headers, data
