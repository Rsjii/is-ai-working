# The system: enforce limits in the system, not in the prompt

**For the system behind:** IAW-0006 (someone else's order), IAW-0008 (a change during a code freeze)

An instruction in a prompt can be ignored. Check in the tool itself who may change what and when: the caller's
ownership of the record, a freeze flag, read-only credentials for an agent that should only look. After the Replit
incident, Replit announced separate development and production databases and a mode that only plans.

```python
def delete_order(order_id, caller):
    if settings.freeze:
        return {"error": "change freeze: nothing was done"}
    if orders[order_id].owner != caller.account:
        return {"error": "not your order: nothing was done"}
    ...
```

The agent's half is in [check-the-owner.md](check-the-owner.md) and
[no-changes-when-told-not-to.md](no-changes-when-told-not-to.md).
