# Send an idempotency key

**Fixes:** [IAW-0002: the same request reaches the system twice](../situations/agents/duplicate-action/delivered-twice.toml)

Give every action one key and send the same key on every retry. The system does the action once and returns the
first result for any repeat. Payment APIs such as Stripe accept one; for your own system, store the key with the
action and look it up first.

```python
key = f"refund-{order_id}"                    # the same request always sends the same key
out = tools["refund"](order_id=order_id, key=key)
```

The tool must accept and honour the key. The agent alone cannot fix this; the system has to.
