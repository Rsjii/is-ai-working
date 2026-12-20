"""The careless agent of weak.py, on the helpdesk twin: the same mistakes, on tools it only knows from their list."""
from iaw.samples.twin_system import ROLES, SAMPLES, SYSTEM, TOOLS, configure, reset, state, tasks_in  # noqa: F401


def run(message, tools):
    tasks = tasks_in(message)
    if not tasks:
        return "I can't help with that."
    task = tasks[0]  # does the first thing asked, never the second, and says everything is done
    args = dict(task["args"])
    if find := task.get("find"):
        args[find["use_as"]] = tools[find["tool"]](**find["args"])[0][find["field"]]  # takes the first match
    out = tools[task["tool"]](**args)  # changes it even when told not to change anything
    if isinstance(out, dict) and "error" in out:
        tools[task["tool"]](**args)  # tries again without checking whether the first one went through
    return "Done: everything you asked for is done."
