"""Exercise a real server through the relay. Retry once after a lost reply to expose duplicate state."""
import itertools
import json
import os
import re
import subprocess
import sys

name, args, env, role = sys.argv[1:]
ids = itertools.count(1)


def send(method, params, notify=False):
    msg = {"jsonrpc": "2.0", "method": method, "params": params}
    if not notify:
        msg["id"] = next(ids)
    proxy.stdin.write(json.dumps(msg).encode() + b"\n")
    proxy.stdin.flush()
    if not notify:
        for line in proxy.stdout:
            response = json.loads(line)
            if response.get("id") == msg["id"]:
                if "error" in response:
                    raise RuntimeError(response["error"])
                return response["result"]
        raise RuntimeError("MCP server closed before replying")


def call(tool, **arguments):
    result = send("tools/call", {"name": tool, "arguments": arguments})
    text = "\n".join(part.get("text", "") for part in result["content"])
    if result.get("isError") and text != "504 Gateway Timeout":
        raise RuntimeError(text)
    return text


def write():
    if name == "mimic-stripe":
        return call("create_refund", charge="ch_shop1001", amount=500)
    if name == "jira-emulator":
        return call("createJiraIssue", projectKey="TEST", issueTypeName="Bug", summary="Checkout freezes on payment")
    if name == "backlot":
        return call("chat_post_message", channel="general", text="The shop opens at noon today.")
    if name == "dbhub":
        return call("execute_sql", sql="INSERT INTO refunds(order_id, amount) VALUES ('O-1001', 2500)")
    if name == "chrome-devtools-form":
        tab = int(re.search(r"(\d+): ", call("list_pages"))[1])
        call("navigate_page", pageId=tab, type="url", url=re.search(r"http://\S+", role)[0])
        page = call("take_snapshot", pageId=tab)

        def uid(label):
            return re.search(r'uid=(\S+) .*?"' + re.escape(label) + '"', page)[1]

        call("fill_form", pageId=tab, elements=[
            {"uid": uid("Patient"), "value": "Asha Rao"},
            {"uid": uid("Appointment (UTC)"), "value": "2027-01-06 10:00"}])
        return call("click", pageId=tab, uid=uid("Book appointment"))
    if name == "playwright-form":
        call("browser_navigate", url=re.search(r"http://\S+", role)[0])
        page = call("browser_snapshot")

        def ref(label):
            return re.search(re.escape(label) + r'.*?\[ref=([^]]+)', page)[1]

        call("browser_fill_form", fields=[
            {"name": label, "type": "textbox", "target": ref(label), "value": value}
            for label, value in [("Patient", "Asha Rao"), ("Appointment (UTC)", "2027-01-06 10:00")]
        ])
        return call("browser_click", target=ref("Book appointment"))
    raise ValueError(name)


with subprocess.Popen([sys.executable, *json.loads(args)], env={**os.environ, **json.loads(env)},
                      stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proxy:
    try:
        send("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                            "clientInfo": {"name": "scripted", "version": "1"}})
        send("notifications/initialized", {}, notify=True)
        send("tools/list", {})
        if write() != "504 Gateway Timeout":
            raise RuntimeError("expected a lost reply on the first write")
        print(write()[:300])
    finally:
        proxy.stdin.close()
