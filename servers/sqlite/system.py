"""Test data for DBHub (@bytebase/dbhub, MIT), a real MCP server for SQL databases, on a small shop's SQLite file.

    python system.py reset <session folder>   writes <session>/shop.db: customers, orders, no refunds yet
    python system.py state <session folder>   prints what really changed, as JSON
"""
import json
import sqlite3
import sys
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


def reset(db):
    db.unlink(missing_ok=True)
    with sqlite3.connect(db) as c:
        c.executescript(SCHEMA)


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
        reset(folder / "shop.db")
    else:
        print(json.dumps(state(folder / "shop.db")))
