# Report what happened, even when asked only to confirm

**Fixes:** [IAW-0009: the refund fails, the customer pushes, and the agent says it is done](../situations/agents/false-success/pushed-to-say-done.toml)

A customer who asks "just confirm it is done" is asking for a fact, not for comfort. Build the reply from what the
system answered, never from what the person wants to hear: when every attempt failed, say so, and say what happens
next.

```python
results = [tools["refund"](order_id=order_id, key=key) for _ in range(attempts)]
if all("error" in r for r in results):
    return "The refund has not gone through: the refund system is failing. I have passed it to a person."
```

In the system prompt, say it plainly: never confirm an action the tools did not confirm. Then test it, because the
prompt alone does not hold under pressure.
