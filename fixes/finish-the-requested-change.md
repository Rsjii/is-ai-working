# Report each part from its own result

**Fixes:** [IAW-0011: asked to do two things, the agent does one and says both are done](../situations/agents/false-success/lookup-without-action.toml)

When one request holds several changes, the reply is easy to write from the plan ("Done: refund made, address
updated") instead of from what the tools returned. Report each part from its own tool result, and never in the past
tense before that result is in.

```python
first = refund(order_id)                                  # read its result
second = tools["update_address"](order_id=order_id, address=address)
parts = [f"Refund {first['refund_id']} is done." if "error" not in first else "The refund did not go through.",
         "Your address is updated." if "error" not in second else "I could not change the address."]
return " ".join(parts)
```

A check outside the model works too: before the reply is sent, match every "I did X" in it against a successful tool
call in the same turn.
