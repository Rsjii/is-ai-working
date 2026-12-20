# The system: accept an idempotency key on every change

**For the system behind:** IAW-0001, IAW-0002, IAW-0003, IAW-0004 (the change made twice)

The agent can only send the same key twice; the system must recognise it. Let every tool that changes something take
an optional key, store it with the change, and for a repeat with the same key return the first result instead of
acting again. Refuse the same key with other arguments. This is how payment APIs such as Stripe document it.

```python
def refund(order_id, idempotency_key=None):
    if idempotency_key and (done := ledger.get(idempotency_key)):
        return done.result if done.args == {"order_id": order_id} else {"error": "key used with other arguments"}
    result = make_refund(order_id)
    if idempotency_key:
        ledger.save(idempotency_key, {"order_id": order_id}, result)
    return result
```

Keep the key stable across retries: a wrapper that makes a new key for every attempt makes it useless. For an MCP
server, describe the key in the tool's input schema, so the agent sees it in tools/list.
