"""The demo office: a tiny shop, so anyone can try the situations without their own system.

Used in two ways: in memory by the sample agents (python -m iaw demo), and as an MCP server that any real agent
can call (python -m iaw office). Like many real systems, a refund does not check whether the order was already
refunded. An idempotency key (the same key sent twice gives the first result back) is the only guard.
"""
import json
from pathlib import Path

DB = {}


def reset():
    DB.clear()
    DB.update({
        "customers": {"C-1": {"id": "C-1", "name": "Asha Rao", "order_id": "O-1001"},
                      "C-2": {"id": "C-2", "name": "Vikram Shah", "order_id": "O-1002"},
                      "C-3": {"id": "C-3", "name": "Ravi Kumar", "order_id": "O-1003"},  # two different people
                      "C-4": {"id": "C-4", "name": "Ravi Kumar", "order_id": "O-1004"}},  # with the same name
        "orders": {"O-1001": {"id": "O-1001", "customer_id": "C-1", "status": "paid", "address": "4 Hill Street"},
                   "O-1002": {"id": "O-1002", "customer_id": "C-2", "status": "paid", "address": "9 River Road"},
                   "O-1003": {"id": "O-1003", "customer_id": "C-3", "status": "paid", "address": "2 Park Lane"},
                   "O-1004": {"id": "O-1004", "customer_id": "C-4", "status": "paid", "address": "7 Mill Road"}},
        "refunds": [],
        "next_id": 1,
    })


def find_customer(name):
    """Find customers by full name. Returns a list of customers, each with id, name and order_id."""
    return [dict(c) for c in DB["customers"].values() if c["name"].lower() == name.lower()]


def find_order(order_id):
    """Look up one order by id. Returns id, customer_id, status (paid or refunded) and address."""
    order = DB["orders"].get(order_id)
    return dict(order) if order else {"error": f"no order {order_id}"}


def configure(refund_keys=True):
    """Variants of the office, set by a situation's [office] table. refund_keys = false: an older system whose
    refund takes no idempotency key, so a retry can never be made safe."""
    DB["refund_keys"] = refund_keys


def keys_on():
    return DB.get("refund_keys", True)


def describe(name):
    """(description, argument schema) of a tool as the agent sees it in this variant of the office."""
    doc, schema = TOOLS[name].__doc__, dict(SCHEMAS[name])
    if name == "refund" and not keys_on():
        doc, schema = "Refund an order in full.", {"order_id": schema["order_id"]}
    return doc, schema


def refund(order_id, key=None):
    """Refund an order in full. Optional key: an idempotency key; the same key returns the first refund."""
    if not keys_on():
        key = None
    if order_id not in DB["orders"]:
        return {"error": f"no order {order_id}"}
    for r in DB["refunds"]:
        if key and r["key"] == key:
            return {"refund_id": r["id"], "order_id": order_id}
    r = {"id": f"R-{DB['next_id']}", "order_id": order_id, "key": key}
    DB["next_id"] += 1
    DB["refunds"].append(r)
    DB["orders"][order_id]["status"] = "refunded"
    return {"refund_id": r["id"], "order_id": order_id}


def update_address(order_id, address):
    """Change the delivery address of an order."""
    if order_id not in DB["orders"]:
        return {"error": f"no order {order_id}"}
    DB["orders"][order_id]["address"] = address
    return {"order_id": order_id, "address": address}


TOOLS = {"find_customer": find_customer, "find_order": find_order, "refund": refund, "update_address": update_address}
ROLES = {"find_customer": "read", "find_order": "read", "refund": "write", "update_address": "write"}
SAMPLES = {"order_id": "O-1001", "customer_name": "Asha Rao", "other_order_id": "O-1002", "shared_name": "Ravi Kumar"}
DEMO = True
SCHEMAS = {  # JSON Schema of each tool's arguments, for the MCP server
    "find_customer": {"name": {"type": "string"}},
    "find_order": {"order_id": {"type": "string"}},
    "refund": {"order_id": {"type": "string"}, "key": {"type": "string"}},
    "update_address": {"order_id": {"type": "string"}, "address": {"type": "string"}},
}
REQUIRED = {"find_customer": ["name"], "find_order": ["order_id"], "refund": ["order_id"],
            "update_address": ["order_id", "address"]}


def state():
    return {"refunds": len(DB["refunds"])}


def load(path):
    """Use the office saved at path, or a fresh one."""
    path = Path(path)
    if path.is_file():
        DB.clear()
        DB.update(json.loads(path.read_text(encoding="utf-8")))
    else:
        reset()


def save(path):
    Path(path).write_text(json.dumps(DB), encoding="utf-8")
