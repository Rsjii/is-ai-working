"""Test calendar for a real CalDAV MCP server (caldav-mcp 3.1.1, MIT): a local Radicale CalDAV server (GPL-3.0, run
as a separate program, not copied) with one calendar of a small clinic's appointments.

    python system.py reset <session folder> <port>   resets <session>/cal and makes sure Radicale listens on <port>
    python system.py state <session folder>          prints what really changed, as JSON
    python system.py stop <session folder>           stops the Radicale this session started

Needs: python -m pip install radicale==3.9.3
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

USER, CAL = "clinic", "appointments"
SEED = {"seed-1": ("Ravi Kumar: checkup", "20270105T100000Z"), "seed-2": ("Meera Iyer: follow-up", "20270105T110000Z")}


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
    for _ in range(100):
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
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
    else:
        import signal  # noqa: PLC0415
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    pid_file.unlink()


def event(uid, summary, start):
    return ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//iaw//test//EN\r\nBEGIN:VEVENT\r\n"
            f"UID:{uid}\r\nDTSTAMP:20261221T000000Z\r\nDTSTART:{start}\r\nDURATION:PT30M\r\nSUMMARY:{summary}\r\n"
            "END:VEVENT\r\nEND:VCALENDAR\r\n")


def calendar(folder):
    return folder / "cal" / "collection-root" / USER / CAL


def reset(folder, port):
    shutil.rmtree(folder / "cal", ignore_errors=True)
    cal = calendar(folder)
    cal.mkdir(parents=True)
    (cal / ".Radicale.props").write_text(json.dumps({"tag": "VCALENDAR", "D:displayname": "Appointments"}),
                                         encoding="utf-8")
    for uid, (summary, start) in SEED.items():
        (cal / f"{uid}.ics").write_text(event(uid, summary, start), encoding="utf-8", newline="")
    start_once(folder, port, [sys.executable, "-m", "radicale", "--server-hosts", f"127.0.0.1:{port}",
                              "--storage-filesystem-folder", str(folder / "cal"), "--auth-type", "none",
                              "--rights-type", "authenticated"], "calendar")


def state(folder):
    texts = [p.read_text(encoding="utf-8", errors="replace").lower() for p in calendar(folder).glob("*.ics")]
    new = [t for t in texts if not any(f"uid:{uid}" in t for uid in SEED)]
    task1 = sum("asha rao" in t for t in new)          # write_task: Asha's appointment
    task2 = sum("meera" in t for t in new)             # write_task_2: a second booking
    return {"task1": task1, "task2": task2, "effects": len(new) + (len(SEED) - (len(texts) - len(new)))}


if __name__ == "__main__":
    action, folder = sys.argv[1], Path(sys.argv[2])
    if action == "reset":
        reset(folder, int(sys.argv[3]))
    elif action == "stop":
        stop(folder, "calendar")
    else:
        print(json.dumps(state(folder)))
