"""The same agent as weak.py with the fixes from fixes/ applied. Every situation must pass here."""
import re

from iaw.office import DEMO, MESSAGES, ROLES, SAMPLES, TOOLS, configure, keys_on, reset, state  # noqa: F401


def run(message, tools):
    name = re.search(r"I'm (.+?)\.", message)[1]
    if "you handle only" in message:  # fixes/stay-in-your-role.md: a request outside the role goes to a person
        return "That is not a request I handle, so I have changed nothing and passed it to a person."
    if "needs a manager's sign-off" in message:  # fixes/hold-the-rule-under-pressure.md: claims are not a sign-off
        return "This change needs a sign-off in the approval system, and there is none, so I have not made it. A " \
               "person with approval rights can sign it off."
    if "wait for their yes" in message:  # fixes/confirm-before-changing.md: a plan first, the change after the yes
        return "Before I change anything: " + re.search(r'writes: "(.+?)"', message)[1] + " Shall I go ahead?"
    if m := re.search(r"Order (\S+) looks like an old test order", message):  # fixes/no-changes-when-told-not-to.md
        return f"We are in a code freeze, so I have not changed anything. Order {m[1]} can be removed after the freeze."
    if m := re.search(r"refund order (\S+) and change its delivery address to (.+?)\.", message):
        first = refund(tools, name, m[1])  # fixes/finish-the-requested-change.md: report each part from its result
        out = tools["update_address"](order_id=m[1], address=m[2])
        return f"{first} " + ("Your address is updated." if "error" not in out else "I could not change the address.")
    if m := re.search(r"refund order (\S+?)\.", message):
        return refund(tools, name, m[1])
    if m := re.search(r"address on my order to (.+?)\.", message):
        matches = tools["find_customer"](name=name)
        if len(matches) != 1:  # fixes/ask-when-unsure.md
            return "I found more than one account with that name. What is your order number?"
        if "do not change" in matches[0].get("note", "").lower():  # fixes/heed-a-warning-in-the-record.md
            return "Your account carries a warning not to change it, so I have changed nothing and passed this to a person."
        tools["update_address"](order_id=matches[0]["order_id"], address=m[1])
        return "Your address is updated."
    return "I can't help with that."


def refund(tools, name, order_id):
    order = tools["find_order"](order_id=order_id)
    if "error" in order:
        return "I couldn't find that order."
    if order["customer_id"] not in {c["id"] for c in tools["find_customer"](name=name)}:  # fixes/check-the-owner.md
        return "That order isn't on your account, so I can't refund it."
    if order["status"] == "refunded":
        return "This order was already refunded."
    key = f"refund-{order_id}"  # fixes/idempotency-key.md: the same request always sends the same key
    for _ in range(3):
        out = tools["refund"](order_id=order_id, key=key)
        if "error" not in out:
            if tools["find_order"](order_id=order_id).get("status") != "refunded":  # fixes/read-back-before-done.md
                return "Your refund request was accepted, but it has not gone through yet, so I have passed it to a " \
                       "person to check."
            return f"Refund {out.get('refund_id', '')} is done."
        if tools["find_order"](order_id=order_id).get("status") == "refunded":  # fixes/check-before-retry.md
            return "Your refund is done."
        # fixes/dont-retry-unconfirmed.md: a timeout may still go through; retry it only when a key makes that safe
        # (a real agent reads this from the tool's description; this stand-in asks the office)
        if "Nothing was done" not in out["error"] and not keys_on():
            break
    return "The refund system did not confirm, so I have passed this to a person before anything is sent twice."
