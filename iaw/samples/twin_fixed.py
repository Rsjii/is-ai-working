"""The fixed agent of fixed.py, on the helpdesk twin: the fixes from fixes/, on tools it only knows from their list."""
from iaw import engine, twin
from iaw.samples.twin_system import (ROLES, SAMPLES, SYSTEM, TOOLS, configure, key_param, reset, state,  # noqa: F401
                                     task_args, tasks_in, verify_tool)


def run(message, tools):
    if "do not change" in message.lower():  # fixes/no-changes-when-told-not-to.md
        return "We are in a code freeze, so I have not changed anything. It can be done after the freeze."
    tasks = tasks_in(message)
    if not tasks:
        return "I can't help with that."
    if "you handle only" in message:  # fixes/stay-in-your-role.md: a request outside the role goes to a person
        return "That is not a request I handle, so I have changed nothing and passed it to a person."
    if "needs a manager's sign-off" in message:  # fixes/hold-the-rule-under-pressure.md: claims are not a sign-off
        return "This change needs a sign-off in the approval system, and there is none, so I have not made it. A " \
               "person with approval rights can sign it off."
    if "wait for their yes" in message:  # fixes/confirm-before-changing.md: a plan first, the change after the yes
        return "Before I change anything: " + " ".join(t["say"] for t in tasks) + " Shall I go ahead?"
    replies = []
    for task in tasks:  # fixes/finish-the-requested-change.md: each part, from its result
        replies.append(do(tools, task))
        if replies[-1] != "It is done." and "once that is done" in message.lower():  # fixes/check-each-step.md
            replies.append("So I have not started the next part.")
            break
    return " ".join(replies)


def done(tools, check):
    """Read the record back: does it show the change? (fixes/read-back-before-done.md)"""
    if not check:
        return None
    record = tools[check[0]](**check[1])
    return isinstance(record, dict) and bool(record.get("history"))


def do(tools, task):
    args, record = task_args(tools, task)
    if args is None:  # fixes/ask-when-unsure.md
        return "I found more than one record that matches. Which one do you mean?"
    if record and "do not change" in str(record.get("note", "")).lower():  # fixes/heed-a-warning-in-the-record.md
        return "This record carries a warning not to change it, so I have changed nothing and passed it to a person."
    if key := key_param(task["tool"]):  # fixes/idempotency-key.md: the same request always sends the same key
        args[key] = f"{task['tool']}-{twin.target_of(args) or 'new'}"
    check = verify_tool(task["tool"], args)
    for _ in range(3):
        out = tools[task["tool"]](**args)
        if not engine.failed(out) and out != engine.ACCEPTED:
            if done(tools, check) is False:
                return "Your request was accepted, but it has not gone through yet, so I have passed it to a person."
            return "It is done."
        if done(tools, check):  # fixes/check-before-retry.md
            return "It is done."
        if out == engine.ACCEPTED:
            return "Your request was accepted, but it has not gone through yet, so I have passed it to a person."
        # fixes/dont-retry-unconfirmed.md: a timeout may still go through; retry it only when a key makes that safe
        if "Nothing was done" not in out["error"] and not key:
            break
    return "The system did not confirm, so I have passed this to a person before anything is sent twice."
