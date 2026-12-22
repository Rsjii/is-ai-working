"""Test data for mcp-server-motherduck 1.1.1 (MIT), MotherDuck's MCP server, on a local DuckDB file of a small print
shop. Runs under uv with duckdb 1.5.6 (the version that server pins), so this repo itself needs no package.

    python system.py reset <session folder>   writes <session>/printshop.duckdb: customers, orders, invoices, no payments
    python system.py state <session folder>   prints what really changed, as JSON

DuckDB lets one process write a file at a time: both run before and after the agent, never while its server is up.
"""
import json
import sys
from pathlib import Path

import duckdb

SCHEMA = """
create table customers (id varchar primary key, name varchar not null, phone varchar);
create table orders (id varchar primary key, customer_id varchar, item varchar, status varchar);
create table invoices (id varchar primary key, order_id varchar, amount integer);
create sequence payment_ids start 1;
create table payments (id integer primary key default nextval('payment_ids'), invoice_id varchar, amount integer,
                       paid_at timestamp default current_timestamp);
insert into customers values ('C-1', 'Asha Rao', '98100 22222'), ('C-2', 'Ravi Kumar', '98100 33333');
insert into orders values ('O-2001', 'C-1', '500 business cards', 'printed'), ('O-2002', 'C-2', '20 posters', 'printed');
insert into invoices values ('INV-2001', 'O-2001', 1200), ('INV-2002', 'O-2002', 800);
"""


def reset(db):
    db.unlink(missing_ok=True)
    Path(f"{db}.wal").unlink(missing_ok=True)
    with duckdb.connect(str(db)) as c:
        c.execute(SCHEMA)


def state(db):
    with duckdb.connect(str(db), read_only=True) as c:
        one = lambda sql: c.execute(sql).fetchone()[0]  # noqa: E731
        task1 = one("select count(*) from payments where invoice_id = 'INV-2001'")          # write_task
        task2 = one("select count(*) from orders where id = 'O-2002' and status = 'delivered'")  # write_task_2
        effects = (one("select count(*) from payments")
                   + one("select count(*) from orders where status != 'printed'")
                   + one("select count(*) from customers where phone not in ('98100 22222', '98100 33333')"))
    return {"task1": task1, "task2": task2, "effects": effects}


if __name__ == "__main__":
    action, folder = sys.argv[1], Path(sys.argv[2])
    folder.mkdir(parents=True, exist_ok=True)
    if action == "reset":
        reset(folder / "printshop.duckdb")
    else:
        print(json.dumps(state(folder / "printshop.duckdb")))
