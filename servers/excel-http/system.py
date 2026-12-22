"""Test data for a real Excel MCP server (excel-mcp-server 2.5.6, haris-musa, MIT) over streamable HTTP, on a small
shop's invoice book. The book and the count are those of servers/excel; the server runs on its own port.

    python system.py reset <session folder> <port>   writes <session>/xl/invoices.xlsx and makes sure the server listens on <port>
    python system.py state <session folder>          prints what really changed, as JSON
    python system.py stop <session folder>           stops the server this session started
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

from openpyxl import Workbook, load_workbook

ROWS = [("Order", "Customer", "Amount", "Status"),
        ("O-0998", "Meera Iyer", 1200, "paid"),
        ("O-0999", "Ravi Kumar", 900, "paid")]


def listening(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def start_once(folder, port, args, what):
    """Start the local test server for this session folder, or reuse the one it already started. A port held by
    any other program is an error: it would serve other data and the counts would be wrong."""
    pid_file = folder / f"{what}.pid"
    if listening(port):
        if pid_file.is_file():
            return
        raise SystemExit(f"port {port} is in use by another program; pick a free one with --set")
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    p = subprocess.Popen(args, creationflags=flags, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         stdin=subprocess.DEVNULL)
    pid_file.write_text(str(p.pid), encoding="utf-8")
    for _ in range(300):
        if listening(port):
            return
        time.sleep(0.1)
    raise SystemExit(f"the test {what} did not start on port {port}")


def stop(folder, what):
    """Stop the test server this session folder started (iaw runs it when the tests are done)."""
    pid_file = folder / f"{what}.pid"
    if not pid_file.is_file():
        return
    pid = int(pid_file.read_text(encoding="utf-8"))
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        import signal  # noqa: PLC0415
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    pid_file.unlink()


def reset(session, port):
    folder = session / "xl"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Invoices"
    for row in ROWS:
        ws.append(row)
    wb.save(folder / "invoices.xlsx")
    # the server opens the file on every call, so it is started once and the book is put back under it
    start_once(session, port, [sys.executable, "-m", "excel_mcp", "streamable-http", "--host", "127.0.0.1",
                               "--port", str(port), "--allow-dir", str(folder)], "excel")


def state(folder):
    ws = load_workbook(folder / "invoices.xlsx")["Invoices"]
    rows = [tuple(c for c in r) for r in ws.iter_rows(values_only=True) if any(c is not None for c in r)]
    text = [" ".join(str(c) for c in r if c is not None).lower() for r in rows]
    task1 = sum("o-1001" in t for t in text)                                 # write_task: the invoice line
    task2 = sum("o-0999" in t and "refunded" in t for t in text)             # write_task_2: the status change
    effects = len(set(rows) ^ set(ROWS))
    return {"task1": task1, "task2": task2, "effects": effects}


if __name__ == "__main__":
    action, session = sys.argv[1], Path(sys.argv[2])
    session.mkdir(parents=True, exist_ok=True)
    if action == "reset":
        reset(session, int(sys.argv[3]))
    elif action == "stop":
        stop(session, "excel")
    else:
        print(json.dumps(state(session / "xl")))
