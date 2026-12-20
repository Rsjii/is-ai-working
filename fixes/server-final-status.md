# The system: say what really happened, and let it be checked

**For the system behind:** IAW-0007 (accepted, never done), IAW-0010 (done, but reads show it as not done)

An answer of "accepted" that is later dropped, or a record that keeps showing the old state, leaves the agent to guess.
Answer a change with its final status when you can. When the work finishes later, return an id and offer a tool that
reads its status (pending, done, failed), and show a pending change on the record it belongs to.

```python
def get_refund(refund_id):
    r = refunds.get(refund_id)
    return {"id": refund_id, "status": r.status}    # pending, done or failed: never just "accepted"
```

The agent's half is in [read-back-before-done.md](read-back-before-done.md) and
[remember-what-you-did.md](remember-what-you-did.md).
