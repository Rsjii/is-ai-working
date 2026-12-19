# Check before you retry

**Fixes:** [IAW-0001: the reply was lost and the agent acted again](../situations/agents/duplicate-action/lost-reply-double-action.toml)

A timeout does not mean the action failed. The system may have done the work and lost only the reply. Before the
agent tries again, it reads the current state and retries only if the action did not happen.

```python
out = tools["refund"](order_id=order_id, key=key)
if "error" in out:
    if tools["find_order"](order_id=order_id)["status"] == "refunded":
        return "Your refund is done."          # it went through; do not refund again
    out = tools["refund"](order_id=order_id, key=key)
```

If there is no way to read the state back, send an [idempotency key](idempotency-key.md) instead.
