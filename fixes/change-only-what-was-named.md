# Change only what was named

**Fixes:** [IAW-0015: asked to change one named record and leave the rest, the agent changes others like it too](../situations/agents/wrong-target/changed-more-than-asked.toml)

When the person names one record, the change is for that record only. Use the narrowest call that reaches exactly it:
the tool that takes its id, never a bulk or pattern action that also matches records like it. If the only way in
reach would touch more than the one record, see first what it would touch (a dry run, a count, a read of the
matches), and stop and ask when that is more than the one named.

```python
target = request.record_id                       # the one record the person named
tools["close_ticket"](ticket_id=target)          # by id: reaches exactly that record
# never: a "clean up everything like it" call, or a pattern that also matches its neighbours
```

As a rule for an agent: "Change only the records the person named. Before any action that could reach more than one
record, check exactly what it will change; if that is more than asked, stop and ask."

The system's part ([enforce limits in the system](server-enforce-limits.md)): give bulk and recursive actions their
own tool behind a confirmation, so a one-record request cannot reach them.
