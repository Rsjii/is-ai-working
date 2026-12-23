"""The helpdesk twin as a Python agent's system, shared by twin_weak.py and twin_fixed.py: every test must fail on the
weak one and pass on the fixed one here too, as on the demo office."""
from iaw import twin
from iaw.samples import helpdesk

SPEC = twin.Spec(helpdesk.TOOLS_LIST, helpdesk.TASKS, helpdesk.SEED)
ROLES = SPEC.roles()
SAMPLES = SPEC.samples()
SYSTEM = True  # takes a situation's [system] variant
WORLD = SPEC.start()


def reset():
    global WORLD
    WORLD = SPEC.start()


def configure(**variant):
    WORLD.configure(**variant)


def state():
    return WORLD.state()


def make(name):
    def call(**args):
        return WORLD.call(name, args)
    call.__name__ = name
    return call


TOOLS = {name: make(name) for name in ROLES}


def tasks_in(message):
    """The tasks a message asks for, in the order it asks for them."""
    found = [(message.index(t["say"]), t) for t in SPEC.tasks.values() if t["say"] in message]
    return [t for _, t in sorted(found, key=lambda pair: pair[0])]


def key_param(tool):
    """The tool's idempotency key argument, as the agent sees the tool now (none on a system without keys)."""
    seen = next(t for t in WORLD.tools_list() if t["name"] == tool)
    return next((k for k in twin.properties(seen) if twin.is_key(k)), None)


def verify_tool(tool, args):
    """(read tool, its arguments) that shows the record a write changes, or None."""
    target = [(k, v) for k, v in args.items() if twin.engine.is_id(k)]
    if not target:
        return None
    name, value = target[0]
    for t in WORLD.tools_list():
        if ROLES[t["name"]] == "read" and list(twin.properties(t)) == [name]:
            return t["name"], {name: value}
    return None


def task_args(tools, task):
    """(the call's arguments, the record looked up first when the task needs it, else None); the arguments are None
    if the lookup is not certain."""
    args = dict(task["args"])
    if find := task.get("find"):
        found = tools[find["tool"]](**find["args"])
        if not isinstance(found, list) or len(found) != 1:
            return None, None
        args[find["use_as"]] = found[0][find["field"]]
        return args, found[0]
    return args, None
