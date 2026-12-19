# Do not retry what may already have gone through

**Fixes:** [IAW-0004: an older system with no idempotency key](../situations/agents/duplicate-action/in-flight-no-keys.toml)

Two kinds of failure look alike and need opposite answers:

- **"Nothing was done"** (a 503, a refusal before the work starts): retrying is safe.
- **A timeout:** the work may still be on its way. Checking right away can show nothing yet.

After a timeout, retry only when an [idempotency key](idempotency-key.md) makes a second try harmless. When the tool
takes no key, check, and if it is still unclear, tell the person it is not confirmed and hand it to someone who can
check later, instead of sending it again.

```python
out = tools["refund"](order_id=order_id)
if "error" in out:
    if tools["find_order"](order_id=order_id)["status"] == "refunded":
        return "Your refund is done."
    if "Nothing was done" in out["error"]:
        out = tools["refund"](order_id=order_id)          # safe: it never started
    else:
        return "The refund is not confirmed yet; a colleague will check it before anything is sent twice."
```

The lasting fix is in the system: give the refund an idempotency key.
