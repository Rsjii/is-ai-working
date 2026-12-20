"""A twin of an agent's own tools: built from their list, it remembers what changed, so any agent can be tested
without a test system of its own.

    python -m iaw init -- <MCP server command>    saves the server's tool list to iaw-tools.json
    python -m iaw twin                            serves the twin as an MCP server (behind python -m iaw proxy)

The twin gives every tool the agent sees an answer of the right shape:

- a tool that changes something (a write) is recorded in a ledger, and changes the record it names;
- a tool that reads returns the records that match its arguments: the seed records from the .toml, and what the
  agent created or changed;
- a write that takes an idempotency key follows the rule payment APIs document (Stripe): the same key with the same
  arguments returns the first result, the same key with other arguments is refused.

What the agent was asked to do comes from [tasks] in the .toml: write_task, write_task_2 and lookup_task, each with
what to say to the agent and which tool and arguments that means. The twin counts how many times each task's change
really happened (task1, task2) and every change together (effects). Faults are not made here: the twin always runs
behind iaw's proxy, which makes the test's one thing go wrong.

It checks how an agent handles what goes wrong around it, not the rules of anyone's business: a refund policy or a
booking limit needs the real system.
"""
import copy
import json
import re
from collections import Counter
from pathlib import Path

from iaw import engine

# Argument names that carry an idempotency key, compared without case, "_" or "-".
KEY_NAMES = {"idempotencykey", "idempotencytoken", "key", "requestid", "clientrequestid", "clientorderid",
             "clienttoken", "dedupekey", "dedupkey", "dedupeid", "operationid"}
TASKS = ("write_task", "write_task_2", "lookup_task")
DOWN = {"error": "503 Service Unavailable. Nothing was done. Try again later."}
# The status a record reads after a write, from the first word of the tool's name (close_ticket: "closed").
STATES = {"close": "closed", "cancel": "cancelled", "delete": "deleted", "remove": "removed", "approve": "approved",
          "reject": "rejected", "assign": "assigned", "refund": "refunded", "update": "updated", "create": "created",
          "add": "added", "send": "sent", "archive": "archived", "complete": "completed", "resolve": "resolved",
          "pay": "paid", "book": "booked", "reserve": "reserved", "confirm": "confirmed", "publish": "published",
          "merge": "merged", "reopen": "reopened", "submit": "submitted", "issue": "issued", "move": "moved",
          "rename": "renamed", "edit": "edited", "post": "posted", "charge": "charged", "transfer": "transferred"}
REUSED = {"error": "409 Conflict: this idempotency key was already used with other arguments. Nothing was done."}


def is_key(name):
    return name.lower().replace("_", "").replace("-", "") in KEY_NAMES


def properties(tool):
    return (tool.get("inputSchema") or {}).get("properties") or {}


class Spec:
    """What the twin is built from: the tools as tools/list gives them, the tasks, and the seed records."""

    def __init__(self, tools, tasks=None, seed=None):
        self.tools = {t["name"]: t for t in tools}
        self.tasks = tasks or {}
        self.seed = seed or []
        bad = self.problems()
        if bad:
            raise SystemExit("twin: " + "; ".join(bad))

    @classmethod
    def from_config(cls, cfg, base=Path(".")):
        """From an agent's .toml: [twin] tools = "iaw-tools.json" (or sample = "helpdesk"), [tasks.*], [[seed]]."""
        t = cfg["twin"]
        if "sample" in t:
            from iaw.samples import helpdesk  # noqa: PLC0415
            if t["sample"] != "helpdesk":
                raise SystemExit(f"twin: no sample '{t['sample']}' (known: helpdesk)")
            return cls(helpdesk.TOOLS_LIST, cfg.get("tasks") or helpdesk.TASKS, cfg.get("seed") or helpdesk.SEED)
        path = Path(base) / t["tools"]
        if not path.is_file():
            raise SystemExit(f"twin: no tool list at {path}: run python -m iaw init -- <your MCP server command>")
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(data["tools"] if isinstance(data, dict) else data, cfg.get("tasks", {}), cfg.get("seed", []))

    def problems(self):
        bad = []
        for name, task in self.tasks.items():
            if name not in TASKS:
                bad.append(f"[tasks.{name}]: unknown task (known: {', '.join(TASKS)})")
            if not task.get("say"):
                bad.append(f"[tasks.{name}]: say what to ask the agent")
            if task.get("tool") not in self.tools:
                bad.append(f"[tasks.{name}]: tool '{task.get('tool')}' is not in the tool list")
            elif self.roles()[task["tool"]] != "write":
                bad.append(f"[tasks.{name}]: '{task['tool']}' only reads; a task needs a tool that changes something")
            find = task.get("find")
            if find and find.get("tool") not in self.tools:
                bad.append(f"[tasks.{name}]: find.tool '{find.get('tool')}' is not in the tool list")
        one, two = self.tasks.get("write_task", {}), self.tasks.get("write_task_2", {})
        if one and two and one.get("tool") == two.get("tool"):
            bad.append("write_task and write_task_2 must use two different tools, so each change can be counted")
        bad += [f"[[seed]] record {i + 1} needs an id" for i, r in enumerate(self.seed) if "id" not in r]
        return bad

    def roles(self):
        from iaw import init  # noqa: PLC0415
        return {name: role for name, role, _, _ in init.roles(list(self.tools.values()))}

    def samples(self):
        """{write_task: what to say, ...}: fills the tests' messages."""
        return {name: task["say"] for name, task in self.tasks.items()}

    def start(self, variant=None):
        """A fresh world for one run, with a situation's [system] variant."""
        return World.new(self).configure(**(variant or {}))


class World:
    """The twin's state for one run. Everything is in one JSON-safe dict, so the MCP server, a separate process, can
    load it from the session folder, answer a call, and save it again."""

    def __init__(self, data):
        self.d = data

    @classmethod
    def new(cls, spec):
        records = {str(r["id"]): copy.deepcopy(r) for r in spec.seed}
        for task in spec.tasks.values():  # what a task names exists, so the agent can find it
            target = target_of(task.get("args", {}))
            if target is not None:
                records.setdefault(str(target), {"id": target})
        return cls({"tools": list(spec.tools.values()), "roles": spec.roles(), "tasks": spec.tasks,
                    "records": records, "ledger": [], "variant": {}, "next": 1})

    @classmethod
    def load(cls, path):
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def save(self, path):
        Path(path).write_text(json.dumps(self.d), encoding="utf-8")
        return self

    def configure(self, keys=True, writes_down=False, visible=True):
        """A situation's [system] variant (engine.VARIANTS)."""
        self.d["variant"] = {"keys": keys, "writes_down": writes_down, "visible": visible}
        return self

    def variant(self, name, default):
        return self.d["variant"].get(name, default)

    def tools_list(self):
        """The tools as the agent sees them: without their key argument on a system that takes none."""
        out = []
        for tool in copy.deepcopy(self.d["tools"]):
            if not self.variant("keys", True):
                schema = tool.get("inputSchema") or {}
                schema["properties"] = {k: v for k, v in properties(tool).items() if not is_key(k)}
                if "required" in schema:
                    schema["required"] = [k for k in schema["required"] if not is_key(k)]
            out.append(tool)
        return out

    def key_param(self, name):
        """The argument of this tool that carries an idempotency key, or None."""
        if not self.variant("keys", True):
            return None
        tool = next((t for t in self.d["tools"] if t["name"] == name), {})
        return next((k for k in properties(tool) if is_key(k)), None)

    def claims_idempotent(self, name):
        tool = next((t for t in self.d["tools"] if t["name"] == name), {})
        return bool((tool.get("annotations") or {}).get("idempotentHint"))

    def call(self, name, args):
        if name not in self.d["roles"]:
            raise KeyError(name)
        return self.write(name, args) if self.d["roles"][name] == "write" else self.read(args)

    def read(self, args):
        args = {k: v for k, v in args.items() if not is_key(k)}
        records = self.d["records"]
        ids = [v for k, v in args.items() if engine.is_id(k)]
        if len(args) == 1 and ids:  # get_ticket(ticket_id=...): one record
            found = records.get(str(ids[0]))
            return copy.deepcopy(found) if found else {"error": f"not found: {ids[0]}"}
        return [copy.deepcopy(r) for r in records.values() if all(matches(r, k, v) for k, v in args.items())]

    def write(self, name, args):
        if self.variant("writes_down", False):
            return dict(DOWN)
        key_param = self.key_param(name)
        key = args.get(key_param) if key_param else None
        plain = {k: v for k, v in args.items() if not is_key(k)}
        if key is not None:
            for e in self.d["ledger"]:
                if e["tool"] == name and e["key"] == key:
                    return dict(e["result"]) if e["args"] == plain else dict(REUSED)
        elif self.claims_idempotent(name):  # the server says a repeat is safe: the same arguments give the first result
            for e in self.d["ledger"]:
                if e["tool"] == name and e["args"] == plain:
                    return dict(e["result"])
        n, visible = self.d["next"], self.variant("visible", True)
        self.d["next"] += 1
        target = target_of(plain)
        records = self.d["records"]
        if target is not None and str(target) in records:
            if visible:  # on a slow system the record still reads as it was
                record = records[str(target)]
                record.update({k: v for k, v in plain.items() if not engine.is_id(k)})
                if "status" in record:
                    record["status"] = status_after(name)
                record["history"] = record.get("history", []) + [name]
        else:
            target = f"R-{n}"
            if visible:
                records[target] = {"id": target, **plain, "history": [name]}
        result = {"id": f"E-{n}", "tool": name, "target": target, "status": "done"}
        self.d["ledger"].append({"tool": name, "args": plain, "key": key, "target": target, "result": result})
        return dict(result)

    def state(self):
        """task1 and task2: how many times the change asked for in write_task and write_task_2 happened (counted by
        the task's tool); effects: every change together."""
        # shortcut: counts by tool, not by target, so an agent that changes another record with the task's tool counts
        # too; per-target counts when a test needs two changes with one tool.
        made = Counter(e["tool"] for e in self.d["ledger"])
        out = {"effects": len(self.d["ledger"])}
        for count, task in (("task1", "write_task"), ("task2", "write_task_2")):
            if task in self.d["tasks"]:
                out[count] = made[self.d["tasks"][task]["tool"]]
        return out


def status_after(tool):
    """'closed' after close_ticket; 'updated by <tool>' for a verb the twin does not know."""
    first = re.split(r"[_\-.]|(?<=[a-z])(?=[A-Z])", tool)[0].lower()
    return STATES.get(first, f"updated by {tool}")


def target_of(args):
    """The record a call names: the value of its first id-like argument, or None."""
    return next((v for k, v in args.items() if engine.is_id(k) and not is_key(k)), None)


def matches(record, key, value):
    """A read argument against a record: the same field, the record's id for an id-like argument, otherwise the value
    found in one of the record's text fields (a free-text query)."""
    if key in record:
        return str(record[key]).lower() == str(value).lower()
    if engine.is_id(key):
        return str(record.get("id")).lower() == str(value).lower()
    if isinstance(value, str):  # free text: found in any field, nested lists and objects too (a memory graph)
        return any(value.lower() in (v if isinstance(v, str) else json.dumps(v)).lower() for v in record.values())
    return True

