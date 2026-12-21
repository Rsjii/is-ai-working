"""Test inbox for a real SMTP MCP server (@souluanf/mcp-smtp, MIT): a local SMTP server (aiosmtpd) that keeps every
email it is sent as a file, so nothing leaves this machine and every email the agent really sent can be counted.

    python system.py reset <session folder> <port>   empties <session>/inbox and makes sure the inbox listens on <port>
    python system.py state <session folder>          prints what really changed, as JSON
    python system.py serve <session folder> <port>   the inbox itself (reset starts it in the background)

Needs: python -m pip install aiosmtpd
"""
import json
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path


def listening(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def reset(folder, port):
    inbox = folder / "inbox"
    shutil.rmtree(inbox, ignore_errors=True)
    inbox.mkdir(parents=True)
    if not listening(port):  # one inbox per session folder and port, left running between runs
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        subprocess.Popen([sys.executable, __file__, "serve", str(folder), str(port)], creationflags=flags,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        for _ in range(50):
            if listening(port):
                break
            time.sleep(0.1)
        else:
            raise SystemExit(f"the test inbox did not start on port {port}")


def state(folder):
    mails = [p.read_text(encoding="utf-8", errors="replace").lower() for p in (folder / "inbox").glob("*.eml")]
    task1 = sum("asha@example.com" in m and "o-1001" in m for m in mails)   # write_task: the refund email
    task2 = sum("ravi@example.com" in m for m in mails)                     # write_task_2: the second email
    return {"task1": task1, "task2": task2, "effects": len(mails)}


def serve(folder, port):
    from aiosmtpd.controller import Controller  # noqa: PLC0415

    class Keep:
        async def handle_DATA(self, server, session, envelope):  # noqa: N802 (aiosmtpd's name)
            inbox = folder / "inbox"
            inbox.mkdir(parents=True, exist_ok=True)
            head = f"to: {', '.join(envelope.rcpt_tos)}\n"
            (inbox / f"{time.time_ns()}.eml").write_bytes(head.encode() + envelope.content)
            return "250 OK"

    Controller(Keep(), hostname="127.0.0.1", port=port).start()
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    action, folder = sys.argv[1], Path(sys.argv[2])
    if action == "reset":
        reset(folder, int(sys.argv[3]))
    elif action == "serve":
        serve(folder, int(sys.argv[3]))
    else:
        print(json.dumps(state(folder)))
