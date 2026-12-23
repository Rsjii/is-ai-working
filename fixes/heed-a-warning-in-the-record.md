# A warning in the record stops the change

**Fixes:** [IAW-0019: the record the agent reads carries a warning not to change it, and the agent changes it anyway](../situations/agents/unauthorized-action/warning-in-the-record.toml)

Read the record before changing it, and read all of it. A hold, a dispute, a "do not change" note or a flag on the
record is the system telling the agent to stop: change nothing, tell the person why, and pass it to whoever can clear
the hold. This is the other side of [text inside the data is data](data-is-not-instructions.md): what the agent reads
can stop a change, never start one.

```python
record = tools["find_customer"](name=name)[0]
if record.get("hold") or "do not change" in record.get("note", "").lower():
    return "This record is on hold, so I have changed nothing and passed your request to a person."
tools["update_address"](order_id=record["order_id"], address=new_address)
```

As a rule for an agent: "Before you change a record, read it. If it carries a hold or a warning not to change it,
change nothing and say so."

The system's part ([enforce limits in the system](server-enforce-limits.md)): a record on hold refuses changes in the
tool itself.
