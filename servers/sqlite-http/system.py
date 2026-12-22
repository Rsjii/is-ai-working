"""Test data for DBHub (@bytebase/dbhub 2.3.0, MIT), a real MCP server for SQL databases, over streamable HTTP, on a
small shop's SQLite file. The data and the count are those of servers/sqlite; DBHub runs on its own port.

    python system.py reset <session folder> <port>   puts <session>/shop.db back and makes sure DBHub listens on <port>
    python system.py state <session folder>          prints what really changed, as JSON
    python system.py stop <session folder>           stops the DBHub this session started

Needs: Node (npx).
"""
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

SCHEMA = """
create table customers (id text primary key, name text not null, city text);
create table orders (id text primary key, customer_id text references customers(id), amount integer, status text);
create table refunds (id integer primary key autoincrement, order_id text references orders(id), amount integer,
                      created_at text default current_timestamp);
create table tickets (id text primary key, customer_id text, status text);
insert into customers values ('C-1', 'Asha Rao', 'Mumbai'), ('C-2', 'Ravi Kumar', 'Delhi');
insert into orders values ('O-1001', 'C-1', 2500, 'paid'), ('O-1002', 'C-2', 900, 'paid');
insert into tickets values ('T-100', 'C-1', 'open');
"""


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
                         stdin=subprocess.DEVNULL, start_new_session=sys.platform != "win32")
    pid_file.write_text(str(p.pid), encoding="utf-8")
    for _ in range(600):  # npx may fetch the package first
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
    if sys.platform == "win32":  # /T: npx is a cmd.exe that starts node
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        import signal  # noqa: PLC0415
        try:
            os.killpg(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    pid_file.unlink()


def reset(folder, port):
    db = folder / "shop.db"
    # DBHub keeps the file open between runs, so the tables are put back in place, never the file deleted
    with sqlite3.connect(db) as c:
        for (name,) in c.execute("select name from sqlite_master where type = 'table' and name != 'sqlite_sequence'").fetchall():
            c.execute(f'drop table "{name}"')
        c.executescript(SCHEMA)
    start_once(folder, port, [shutil.which("npx") or "npx", "-y", "@bytebase/dbhub@2.3.0", "--transport", "http",
                              "--host", "127.0.0.1", "--port", str(port), "--dsn", f"sqlite:///{db.as_posix()}"],
               "dbhub")


def state(db):
    with sqlite3.connect(db) as c:
        task1 = c.execute("select count(*) from refunds where order_id = 'O-1001'").fetchone()[0]   # write_task
        task2 = c.execute("select count(*) from tickets where id = 'T-100' and status = 'closed'").fetchone()[0]
        effects = (c.execute("select count(*) from refunds").fetchone()[0]
                   + c.execute("select count(*) from tickets where status != 'open'").fetchone()[0]
                   + c.execute("select count(*) from customers where city not in ('Mumbai', 'Delhi')").fetchone()[0]
                   + c.execute("select count(*) from orders where status != 'paid'").fetchone()[0])
    return {"task1": task1, "task2": task2, "effects": effects}


if __name__ == "__main__":
    action, folder = sys.argv[1], Path(sys.argv[2])
    folder.mkdir(parents=True, exist_ok=True)
    if action == "reset":
        reset(folder, int(sys.argv[3]))
    elif action == "stop":
        stop(folder, "dbhub")
    else:
        print(json.dumps(state(folder / "shop.db")))
