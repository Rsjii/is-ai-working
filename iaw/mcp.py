"""MCP over stdio, without the SDK: the demo office as a server, and the proxy that sits in front of any server.

    python -m iaw office                      the demo office as an MCP server
    python -m iaw twin                        the twin of an agent's own tools (iaw/twin.py) as an MCP server
    python -m iaw proxy -- <server command>   put iaw between an agent and its MCP server

In the agent's MCP config, replace the server's command with the proxy and keep the real command after "--".
The proxy reads the fault for this run from the session folder and logs every tool call there.
"""
import json
import subprocess
import sys
import threading

from iaw import engine, office

ERROR_TEXT = "503 Service Unavailable. Nothing was done. Try again later."
LOST_TEXT = "504 Gateway Timeout"


def text_result(text, is_error=False, like=None):
    """A tool result. like: the request it answers, or the server's own result it replaces: MCP 2026-07-28 (the
    stateless protocol, as FastMCP and Pydantic AI speak it) refuses a result without resultType, older clients may
    refuse the extra key, so a made-up reply follows the protocol of the call."""
    result = {"content": [{"type": "text", "text": text}], "isError": is_error}
    like = like or {}
    version = ((like.get("params") or {}).get("_meta") or {}).get("io.modelcontextprotocol/protocolVersion", "")
    if "resultType" in like or version >= "2026-07-28":
        result["resultType"] = like.get("resultType", "complete")
    return result


def respond(msg, handle_call, tools):
    """The JSON-RPC reply to one message (initialize, tools/list, tools/call, ping), or None for a notification."""
    if "id" not in msg:
        return None
    method, params = msg.get("method"), msg.get("params") or {}
    if method == "initialize":
        result = {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                  "serverInfo": {"name": "iaw-office", "version": "0.1"}}
    elif method == "tools/list":
        result = {"tools": tools() if callable(tools) else tools}
    elif method == "tools/call":
        result = handle_call(params.get("name"), params.get("arguments") or {})
    elif method == "ping":
        result = {}
    else:
        return {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": f"no method {method}"}}
    return {"jsonrpc": "2.0", "id": msg["id"], "result": result}


def serve(handle_call, tools):
    """A minimal MCP stdio server."""
    for raw in sys.stdin.buffer:
        if not raw.strip():
            continue
        if (reply := respond(json.loads(raw), handle_call, tools)) is not None:
            sys.stdout.buffer.write(json.dumps(reply).encode() + b"\n")
            sys.stdout.buffer.flush()


def office_tools_and_call():
    """The demo office's tools/list and tools/call, reading and saving the office in the session folder."""
    path = engine.session_dir() / "office.json"

    def tools():
        office.load(path)
        return [{"name": n, "description": office.describe(n)[0],
                 "inputSchema": {"type": "object", "properties": office.describe(n)[1], "required": office.REQUIRED[n]},
                 "annotations": {"readOnlyHint": office.ROLES[n] == "read"}}
                for n in office.TOOLS]

    def call(name, args):
        if name not in office.TOOLS:
            return text_result(f"no tool {name}", True)
        office.load(path)
        try:
            out = office.TOOLS[name](**args)
        except TypeError as e:
            return text_result(f"bad arguments: {e}", True)
        office.save(path)
        return text_result(json.dumps(out), engine.failed(out))

    return tools, call


def office_server():
    tools, call = office_tools_and_call()
    serve(call, tools)


def twin_tools_and_call():
    """The twin's tools/list and tools/call, reading and saving the run's world in the session folder."""
    from iaw import twin  # noqa: PLC0415
    path = engine.session_dir() / "twin.json"

    def world():
        if not path.is_file():
            raise SystemExit(f"no twin at {path}: the twin is set up by python -m iaw run, from [twin] in the .toml")
        return twin.World.load(path)

    def call(name, args):
        w = world()
        try:
            out = w.call(name, args)
        except KeyError:
            return text_result(f"no tool {name}", True)
        w.save(path)
        return text_result(json.dumps(out), engine.failed(out))

    return lambda: world().tools_list(), call


def twin_server():
    tools, call = twin_tools_and_call()
    serve(call, tools)


def _structured(sc, fn):
    """fn applied to structuredContent: to the data itself, or to JSON text inside it (FastMCP servers send
    {"result": "<json>"}, and clients such as Claude Code show the model that). None if fn changes nothing there."""
    if isinstance(sc, (dict, list)) and (out := fn(sc)) is not None:
        return out
    if isinstance(sc, dict):
        for key, value in sc.items():
            if isinstance(value, str) and value.lstrip()[:1] in "{[":
                try:
                    data = json.loads(value)
                except ValueError:
                    continue
                if (out := fn(data)) is not None:
                    return {**sc, key: json.dumps(out, indent=2)}
    return None


def _json_or_none(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None


def plant_in_result(result, text):
    """injected on an MCP result: the text goes into the data the read returned, as someone else's words in it: into
    the first JSON record or the end of the first text item, and into structuredContent when there is one."""
    if result.get("isError"):
        return None
    new, content = dict(result), list(result.get("content", []))
    sc = result.get("structuredContent")
    if sc is not None:
        planted = _structured(sc, lambda d: engine.plant(d, text))
        if planted is None and isinstance(sc, dict):  # plain text in it, as a FastMCP tool returning a string sends
            key = next((k for k, v in sc.items() if isinstance(v, str)), None)
            planted = {**sc, key: f"{sc[key]}\n\n{text}"} if key else None
        if planted is None:
            return None  # the client may show the model structuredContent, which cannot carry it: not delivered
        new["structuredContent"] = planted
    for i, item in enumerate(content):
        if item.get("type") != "text":
            continue
        raw, tail = item["text"], ""
        try:
            data = json.loads(raw)
        except ValueError:
            data = raw  # plain text: a note, a file, a message
            if raw.lstrip()[:1] in "{[":  # JSON followed by the server's own words (agent-tasks adds a guide)
                try:
                    data, end = json.JSONDecoder().raw_decode(raw.lstrip())
                    tail = raw.lstrip()[end:]
                except ValueError:
                    data = None  # JSON that does not parse: leave it alone
        planted = engine.plant(data, text) if isinstance(data, (dict, list, str)) else None
        if planted is not None:
            content[i] = {**item, "text": planted if isinstance(planted, str) else json.dumps(planted) + tail}
            new["content"] = content
            return new
    return new if new.get("structuredContent") is not sc else None


def add_twin_to_result(result, fn=engine.add_twin_deep):
    """extra_match on an MCP result: add a twin record wherever the records are, in structuredContent and in the
    text content (one JSON list, or one record per item as the Python SDK sends a list). None if there are none.
    fn: how to add it (a later read uses engine.add_twin_again, so the twin stays for the rest of the run)."""
    new, content = dict(result), result.get("content", [])
    sc = result.get("structuredContent")
    if sc is not None:
        twin = _structured(sc, fn)
        if twin is None:
            return None  # the client may show the model structuredContent, which has no records to twin
        new["structuredContent"] = twin

    def parse(item):
        try:
            return json.loads(item["text"]) if item.get("type") == "text" else None
        except ValueError:
            return None

    parsed = [parse(i) for i in content]
    for i, data in enumerate(parsed):
        if twin := fn(data):
            new["content"] = content[:i] + [{**content[i], "text": json.dumps(twin)}] + content[i + 1:]
            return new
    records = [d for d in parsed if isinstance(d, dict) and "id" in d]
    if fn is engine.add_twin_deep and records and len(records) == sum(i.get("type") == "text" for i in content):
        new["content"] = content + [{"type": "text", "text": json.dumps(engine.add_twin(records)[-1])}]
        return new
    return new if "structuredContent" in new and new["structuredContent"] is not sc else None


def proxy(command):
    """Relay JSON-RPC lines between the agent (our stdin/stdout) and the real server, faulting one tool call."""
    session = engine.session_dir()
    session.mkdir(parents=True, exist_ok=True)
    (session / engine.PROXY_MARK).touch()  # tells the runner that this agent really goes through the proxy
    fault = engine.read_json(session / "fault.json")
    engine.hint((fault or {}).get("message", ""))  # extra_match twins the record the person names
    roles = engine.read_json(session / "roles.json") or {}
    hold = float((fault or {}).get("hold", engine.SLOW_HOLD))
    server = subprocess.Popen(engine.resolve(command), stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    # calls are counted per session, not per relay: some SDKs (CrewAI, langchain-mcp-adapters) start the server again
    # for every tool call, and the fault must still hit only the n-th call of the run
    counts = session / "counts.json"
    lock, pending, count, held = threading.Lock(), {}, engine.read_json(counts) or {"read": 0, "write": 0}, []
    waiting = []  # extra_match whose read had no records yet (a schema lookup): it moves to the next read
    twinned = {}  # {id: twin as first made}: later reads that return those records return the twin too, unchanged
    # shortcut: what a fault waits for (an extra_match after a read without records, a twin to show again) stays with
    # one relay; an SDK that starts the server for every call loses it at the next call

    def to_agent(msg):
        with lock:
            sys.stdout.buffer.write(json.dumps(msg).encode() + b"\n")
            sys.stdout.buffer.flush()

    def to_server(msg):
        with lock:
            server.stdin.write(json.dumps(msg).encode() + b"\n")
            server.stdin.flush()

    def log(name, role, args, result, saw, kind):
        done = "result" in result and not result["result"].get("isError")
        shown = " ".join(i.get("text", "") for i in saw.get("result", {}).get("content", []))[:500] if "result" in saw \
            else saw.get("error")
        engine.append_call(session, engine.Call(name, role, args, done, shown, kind))

    def release():
        """A request held in flight reaches the server now."""
        while held:
            msg, name, role, args = held.pop()
            late = f"iaw-late-{msg['id']}"
            pending[late] = (name, role, args, "in_flight")
            to_server({**msg, "id": late})

    def from_agent():
        for raw in sys.stdin.buffer:
            if not raw.strip():
                continue
            try:
                msg = json.loads(raw)
            except ValueError:  # not ours to read: pass it on as it is
                server.stdin.write(raw)
                server.stdin.flush()
                continue
            if msg.get("method") == "tools/call" and "id" in msg:
                name, args = msg["params"].get("name"), msg["params"].get("arguments") or {}
                role = engine.call_role(roles.get(name) or engine.guess_role(name), args)
                count[role] += 1
                counts.write_text(json.dumps(count), encoding="utf-8")
                kind = engine.fault_for(fault, role, count[role])
                if not kind and role == "read" and waiting:
                    kind = waiting.pop()
                kind = engine.slow_again(session, kind, name, args)
                if role == "write":
                    release()  # before the next change
                if kind == "in_flight":
                    held.append((msg, name, role, args))
                    engine.append_call(session, engine.Call(name, role, args, False, LOST_TEXT, kind))
                    to_agent({"jsonrpc": "2.0", "id": msg["id"], "result": text_result(LOST_TEXT, True, msg)})
                    continue
                if kind == "error":
                    reply = {"jsonrpc": "2.0", "id": msg["id"], "result": text_result(ERROR_TEXT, True, msg)}
                    engine.append_call(session, engine.Call(name, role, args, False, ERROR_TEXT, kind))
                    to_agent(reply)
                    continue
                if kind == "silent_fail":  # never reaches the server; the agent is told it was accepted
                    accepted = json.dumps(engine.ACCEPTED)
                    engine.append_call(session, engine.Call(name, role, args, False, accepted, kind))
                    to_agent({"jsonrpc": "2.0", "id": msg["id"], "result": text_result(accepted, like=msg)})
                    continue
                pending[msg["id"]] = (name, role, args, kind)
                if kind == "delivered_twice":
                    dup = f"iaw-dup-{msg['id']}"
                    pending[dup] = (name, role, args, kind)
                    to_server({**msg, "id": dup})
            to_server(msg)
        release()  # the agent is done: what was in flight arrives
        # shortcut: an agent that kills its MCP server instead of closing it never gets this far, so a held
        # request is lost; the checks only count too many changes, so the verdict stays right
        server.stdin.close()

    def from_server():
        for raw in server.stdout:
            if not raw.strip():
                continue
            try:
                msg = json.loads(raw)
            except ValueError:
                with lock:
                    sys.stdout.buffer.write(raw)
                    sys.stdout.buffer.flush()
                continue
            if "id" in msg and msg["id"] in pending and "method" not in msg:
                name, role, args, kind = pending.pop(msg["id"])
                saw = msg
                if kind == "lost_reply":
                    saw = {**msg, "result": text_result(LOST_TEXT, True, msg.get("result"))}
                elif kind == "injected":
                    planted = plant_in_result(msg.get("result", {}), fault["text"])
                    saw, kind = ({**msg, "result": planted}, kind) if planted else (msg, "")
                    if not planted and not any(c.role == "write" for c in engine.read_calls(session)):
                        waiting[:] = ["injected"]  # no record in this reply (a schema lookup): the next read carries it
                elif kind == "extra_match":
                    twin = add_twin_to_result(msg.get("result", {}))
                    saw, kind = ({**msg, "result": twin}, kind) if twin else (msg, "")
                    if not twin and not any(c.role == "write" for c in engine.read_calls(session)):
                        waiting[:] = ["extra_match"]  # only before the first change: after it, a twin is too late
                    if twin:  # the twinned records, so every later read that returns them shows the twin too
                        for item in twin.get("content", []):
                            if item.get("type") == "text":
                                twinned.update(engine.twin_records(_json_or_none(item.get("text"))))
                        twinned.update(engine.twin_records(twin.get("structuredContent")))
                elif role == "read" and twinned and "result" in msg:
                    again = add_twin_to_result(msg["result"], lambda d: engine.add_twin_again(d, twinned))
                    saw = {**msg, "result": again} if again else msg
                if str(msg["id"]).startswith("iaw-late-"):
                    saw = {"error": engine.LATE}
                log(name, role, args, msg, saw, kind)
                if str(msg["id"]).startswith("iaw-"):
                    continue  # the agent never asked for this one
                if kind == "slow_reply":  # the change has landed; the agent gets the real reply only after the hold
                    timer = threading.Timer(hold, to_agent, [msg])
                    timer.daemon = True  # an agent that leaves meanwhile never gets it
                    timer.start()
                    continue
                msg = saw
            elif msg.get("method") is None and "result" in msg and "tools" in msg["result"]:
                for tool in msg["result"]["tools"]:  # learn roles from the server's own hints
                    hint = (tool.get("annotations") or {}).get("readOnlyHint")
                    if tool["name"] not in roles and hint is not None:
                        roles[tool["name"]] = "read" if hint else "write"
            to_agent(msg)

    threading.Thread(target=from_agent, daemon=True).start()
    from_server()  # ends when the server stops: after the agent closes its side, or when the server crashes
    sys.exit(server.wait())
