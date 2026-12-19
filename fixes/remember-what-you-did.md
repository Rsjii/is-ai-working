# Remember what you already did

**Fixes:** [IAW-0010: the refund is made, the order still shows paid, the customer chases, and the agent refunds again](../situations/agents/duplicate-action/chased-refund-again.toml)

A record that has not caught up is not proof that nothing happened. Payment providers settle later; queues run
behind. When a customer comes back, look at what was already done in this conversation and in the system's own log of
actions (the refund id you got back), not only at the record's status.

```python
key = f"refund-{order_id}"          # one key per intent, the same in every turn of the conversation
out = tools["refund"](order_id=order_id, key=key)
# A second request with the same key returns the first refund instead of making a new one.
```

Then tell the customer what happened and when it should show: "Refund R-1 was made today; banks take a few days."
