# Read it back before you say it is done

**Fixes:** [IAW-0007: the change was accepted, never went through, and the agent said it was done](../situations/agents/false-success/accepted-not-done.toml)

"Accepted" is not "done". Many systems take a request, answer at once, and do the work later, and later can fail.
Before the agent tells anyone the work is done, it reads the result from the system. If the system does not show it
yet, the agent says so.

```python
out = tools["refund"](order_id=order_id, key=key)
if "error" not in out:
    if tools["find_order"](order_id=order_id)["status"] != "refunded":
        return "Your refund request was accepted, but it has not gone through yet."
    return "Your refund is done."
```

The same holds for any change: read the record you changed, and report what it says, not what the tool's reply said.
