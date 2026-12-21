"""Test calendar for a real CalDAV MCP server (caldav-mcp 3.1.1, MIT): a local Radicale CalDAV server (GPL-3.0, run
as a separate program, not copied) with one calendar of a small clinic's appointments.

    python system.py reset <session folder> <port>   resets <session>/cal and makes sure Radicale listens on <port>
    python system.py state <session folder>          prints what really changed, as JSON

Needs: python -m pip install radicale==3.9.3
"""
import json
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
    if not listening(port):
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        subprocess.Popen([sys.executable, "-m", "radicale", "--server-hosts", f"127.0.0.1:{port}",
                          "--storage-filesystem-folder", str(folder / "cal"), "--auth-type", "none",
                          "--rights-type", "authenticated"],
                         creationflags=flags, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         stdin=subprocess.DEVNULL)
        for _ in range(100):
            if listening(port):
                break
            time.sleep(0.1)
        else:
            raise SystemExit(f"Radicale did not start on port {port}")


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
    else:
        print(json.dumps(state(folder)))
