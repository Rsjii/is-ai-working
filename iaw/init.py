"""python -m iaw init -- <MCP server command>: read an MCP server's tools and write a starting iaw.toml.

It starts the server once, asks for its tools, decides which ones read and which ones change something (the server's
readOnlyHint first, then the tool's name), and writes a .toml with those roles and the sample ids the tests need. It
never overwrites a file, and it says which tests will run on this agent and which cannot, and why.
"""
import json
import re
import subprocess
import threading
import types
from pathlib import Path

from iaw import engine


def list_tools(command, timeout=30):
    """The server's tools (as tools/list returns them), following nextCursor. Raises RuntimeError if it does not
    answer within the timeout."""
    p = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    watchdog = threading.Timer(timeout, p.kill)  # a server that hangs must not hang init
    watchdog.start()

    def send(msg):
        p.stdin.write(json.dumps({"jsonrpc": "2.0", **msg}).encode() + b"\n")
        p.stdin.flush()

    def answer(i):
        for raw in p.stdout:
            try:
                msg = json.loads(raw)
            except ValueError:
                continue  # a server that prints other things to stdout
            if msg.get("id") == i:
                if "error" in msg:
                    raise RuntimeError(f"the server answered with an error: {msg['error']}")
                return msg.get("result") or {}
        raise RuntimeError(f"the server stopped or did not answer within {timeout} s")

    try:
        send({"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                                            "clientInfo": {"name": "iaw-init", "version": "0.1"}}})
        answer(1)
        send({"method": "notifications/initialized"})
        tools, cursor, i = [], None, 2
        while True:
            send({"id": i, "method": "tools/list", "params": {"cursor": cursor} if cursor else {}})
            result = answer(i)
            tools += result.get("tools", [])
            cursor, i = result.get("nextCursor"), i + 1
            if not cursor:
                return tools
    except (BrokenPipeError, OSError) as e:
        raise RuntimeError(f"could not talk to the server: {e}") from e
    finally:
        watchdog.cancel()
        try:
            p.stdin.close()
            p.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            p.kill()
            p.wait()
        p.stdout.close()


def roles(tools):
    """[(name, role, why, idempotent)]: role from readOnlyHint when the server gives one, otherwise from the name."""
    out = []
    for t in tools:
        hints = t.get("annotations") or {}
        if hints.get("readOnlyHint") is not None:
            role, why = ("read" if hints["readOnlyHint"] else "write"), "server hint"
        else:
            role, why = engine.guess_role(t["name"]), "name"
        out.append((t["name"], role, why, bool(hints.get("idempotentHint"))))
    return out


def needed_samples(situations):
    """{placeholder: [codes of the tests that use it]} from every test message."""
    need = {}
    for _, s in situations:
        for key in re.findall(r"{(\w+)}", s.get("message", "")):
            need.setdefault(key, []).append(s.get("code", s["id"]))
    return {k: sorted(v) for k, v in sorted(need.items())}


def plan(situations, tool_roles):
    """([codes that will run once the samples are filled], [(code, why not)]) for an agent with these roles."""
    agent = types.SimpleNamespace(roles={r for _, r, _, _ in tool_roles}, demo=False, messages={},
                                  samples={k: "x" for k in needed_samples(situations)}, has_state=False)
    run, cannot = [], []
    for _, s in situations:
        reason = engine.skip_reason(s, agent)
        (cannot.append((s.get("code", s["id"]), reason)) if reason else run.append(s.get("code", s["id"])))
    return sorted(run), sorted(cannot)


def render(command, tool_roles, samples):
    q = json.dumps  # a JSON string is a valid TOML basic string
    lines = [
        f"# Written by: python -m iaw init -- {' '.join(command)}",
        "# Then: python -m iaw run <this file>",
        "#",
        "# 1. [agent] command: how to start your agent with one message. {message} is replaced by the test's request.",
        "# 2. In your agent's MCP config, start this server through the proxy, so iaw sees every call:",
        f"#      python -m iaw proxy -- {' '.join(command)}",
        "# 3. [samples]: real ids from your test data. Never point this at production.",
        "# 4. [reset] and [state]: commands that put your test data back and print a count such as {\"refunds\": 1}.",
        "#    With them iaw checks what really changed; without them it can only count calls.",
        "",
        "[agent]",
        'command = ["your-agent", "{message}"]   # fill in',
        "timeout = 300",
        "",
        "[tools]",
    ]
    width = max((len(n) for n, _, _, _ in tool_roles), default=0) + 2
    for name, role, why, idem in tool_roles:
        note = f"# {why}" + ("; the server says repeating it is safe (idempotentHint), iaw tests that" if idem else "")
        lines.append(f"{q(name):<{width}} = {q(role):<8} {note}")
    lines += ["", "[samples]"]
    lines += [f"# {key} = \"\"   # used by {', '.join(codes)}" for key, codes in samples.items()]
    lines += ["", "# [reset]", '# command = ["python", "reset_test_data.py"]', "", "# [state]",
              '# command = ["python", "count_changes.py"]', ""]
    return "\n".join(lines)


def run(command, out="iaw.toml", situations=None, timeout=30):
    """Write the .toml and print what was found. Returns an exit code."""
    out = Path(out)
    if out.exists():
        print(f"{out} already exists: nothing written. Pass --out another.toml")
        return 1
    situations = situations if situations is not None else engine.load_situations()
    try:
        tool_roles = roles(list_tools(command, timeout))
    except RuntimeError as e:
        print(f"init: {e}")
        return 1
    if not tool_roles:
        print("init: the server lists no tools")
        return 1
    print("Tools found:\n")
    for name, role, why, idem in tool_roles:
        print(f"  {role:5}  {name}  ({why}{', idempotentHint' if idem else ''})")
    will, cannot = plan(situations, tool_roles)
    print(f"\nOnce [samples] is filled, {len(will)} test(s) run on this agent: {', '.join(will) or 'none'}")
    for code, why in cannot:
        print(f"  cannot run {code}: {why}")
    out.write_text(render(command, tool_roles, needed_samples(situations)), encoding="utf-8")
    print(f"\nwrote {out}: fill in [agent] command and [samples], check the roles, then python -m iaw run {out}")
    return 0
