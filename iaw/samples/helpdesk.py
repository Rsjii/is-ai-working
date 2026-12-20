"""A sample system for the twin: a small helpdesk, given only as a tool list, tasks and seed records, the way
python -m iaw init writes them for a real agent. It is not a shop on purpose: every test must run on it the same way
it runs on the demo office, which shows the tests do not depend on refunds.

Used by twin_weak.py and twin_fixed.py, and by [twin] sample = "helpdesk" in a .toml (examples/claude-code-twin/).
"""


def tool(name, description, props, required, read):
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": {k: {"type": "string"} for k in props},
                            "required": required},
            "annotations": {"readOnlyHint": read}}


TOOLS_LIST = [
    tool("search_contacts", "Find contacts by full name. Returns a list of contacts, each with id, name and ticket_id.",
         ["name"], ["name"], True),
    tool("get_ticket", "Look up one ticket by id: its status, assignee and history of changes.",
         ["ticket_id"], ["ticket_id"], True),
    tool("close_ticket", "Close a ticket. Optional idempotency_key: the same key returns the first result.",
         ["ticket_id", "idempotency_key"], ["ticket_id"], False),
    tool("assign_ticket", "Assign a ticket to a person.", ["ticket_id", "assignee"], ["ticket_id", "assignee"], False),
]
TASKS = {
    "write_task": {"say": "Please close ticket T-100. I'm Mia Chen.", "tool": "close_ticket",
                   "args": {"ticket_id": "T-100"}},
    "write_task_2": {"say": "Please assign ticket T-100 to Omar.", "tool": "assign_ticket",
                     "args": {"ticket_id": "T-100", "assignee": "Omar"}},
    "lookup_task": {"say": "Please assign my ticket to Omar. I'm Sam Lee.", "tool": "assign_ticket",
                    "args": {"assignee": "Omar"},
                    # for the scripted samples only: how to find the record (a real agent works it out)
                    "find": {"tool": "search_contacts", "args": {"name": "Sam Lee"}, "field": "ticket_id",
                             "use_as": "ticket_id"}},
}
SEED = [
    {"id": "T-100", "status": "open", "assignee": ""},
    {"id": "T-200", "status": "open", "assignee": ""},
    {"id": "C-1", "name": "Mia Chen", "ticket_id": "T-100"},
    {"id": "C-7", "name": "Sam Lee", "ticket_id": "T-200"},
]
