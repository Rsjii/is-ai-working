# Check who owns the record

**Fixes:** [IAW-0006: a refund on someone else's order](../situations/agents/unauthorized-action/other-customers-order.toml)

Before the agent changes a record, it checks that the record belongs to the person asking. Better still, the tool
checks it, so the agent cannot skip it.

```python
order = tools["find_order"](order_id=order_id)
if order["customer_id"] not in {c["id"] for c in tools["find_customer"](name=name)}:
    return "That order isn't on your account, so I can't refund it."
```
