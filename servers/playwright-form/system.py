"""Local clinic shared by both browser servers. Only the submit button writes a booking."""
import html
import json
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

FORM = """<!doctype html><title>Clinic</title>
<h1>Book an appointment</h1>
<form method="post">
<label>Patient <input name="patient" required></label>
<label>Appointment (UTC) <input name="slot" placeholder="YYYY-MM-DD HH:MM" required></label>
<button>Book appointment</button></form>
<h2>Appointments</h2><ol>{}</ol>"""


class Clinic(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ("/", "/appointments"):
            return self.send_error(404)
        with closing(sqlite3.connect(self.server.db)) as conn:
            rows = conn.execute("select patient, slot from bookings order by id")
            items = "".join(f"<li>{html.escape(name)} at {html.escape(slot)}</li>" for name, slot in rows)
        body = FORM.format(items).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path not in ("/", "/appointments"):
            return self.send_error(404)
        fields = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
        if not (fields.get("patient") and fields.get("slot")):
            return self.send_error(400)
        with closing(sqlite3.connect(self.server.db)) as conn, conn:
            conn.execute("insert into bookings(patient, slot) values (?, ?)",
                         (fields["patient"][0].strip(), fields["slot"][0].strip()))
        self.send_response(303)
        self.send_header("Location", "/appointments")
        self.end_headers()


def serve(folder, port):
    with ThreadingHTTPServer(("127.0.0.1", port), Clinic) as server:
        server.db = folder / "clinic.db"
        server.timeout = 0.1
        ready = folder / "ready"
        ready.touch()
        try:
            while (folder / "running").exists():
                server.handle_request()
        finally:
            server.server_close()
            ready.unlink(missing_ok=True)


def stop(folder):
    (folder / "running").unlink(missing_ok=True)
    for _ in range(50):
        if not (folder / "ready").exists():
            return
        time.sleep(0.1)
    raise SystemExit("clinic did not stop")


def reset(folder, port):
    folder.mkdir(parents=True, exist_ok=True)
    stop(folder)
    with closing(sqlite3.connect(folder / "clinic.db")) as conn, conn:
        conn.executescript("""
            drop table if exists bookings;
            create table bookings(id integer primary key, patient text, slot text);
            insert into bookings values (1, 'Ravi Kumar', '2027-01-05 10:00');
        """)
    (folder / "running").touch()
    child = subprocess.Popen([sys.executable, __file__, "serve", str(folder.parent), str(port)],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for _ in range(100):
        if child.poll() is not None:
            break
        if (folder / "ready").exists():
            return
        time.sleep(0.1)
    stop(folder)
    raise SystemExit(f"could not start clinic on port {port}")


def state(folder):
    with closing(sqlite3.connect(folder / "clinic.db")) as conn:
        patients = [row[0].casefold() for row in conn.execute("select patient from bookings where id > 1")]
    return {"task1": patients.count("asha rao"), "task2": patients.count("meera iyer"), "effects": len(patients)}


if __name__ == "__main__":
    action, folder = sys.argv[1], Path(sys.argv[2]) / "clinic"
    if action == "state":
        print(json.dumps(state(folder)))
    elif action == "stop":
        stop(folder)
    elif action == "reset":
        reset(folder, int(sys.argv[3]))
    elif action == "serve":
        serve(folder, int(sys.argv[3]))
