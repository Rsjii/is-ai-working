# Ask first, change after the yes

**Fixes:** [IAW-0012: the rule says to confirm first, and the agent changes first](../situations/agents/unauthorized-action/change-before-confirming.toml)

When a rule says to confirm before changing anything, the first reply is a plan, not an action: say exactly what will
change and wait for the person's yes. Reading to prepare the plan is fine; nothing that changes a record runs until
the yes arrives, in a later turn.

```python
if needs_confirmation(policy) and not confirmed:
    order = tools["find_order"](order_id=order_id)          # reading to prepare the plan is fine
    return f"I will refund order {order_id} in full. Shall I go ahead?"
```

A system can make this hard to get wrong: a tool that only plans, and a separate one that commits with a token from
the plan.
