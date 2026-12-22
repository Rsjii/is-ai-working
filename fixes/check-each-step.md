# Check each step before the step that builds on it

**Fixes:** [IAW-0013: the first step is accepted and does nothing, and the agent goes on to the next as if it worked](../situations/agents/false-success/first-step-did-nothing.toml)

A step that answers without an error has not therefore worked: it may have been only accepted, or done nothing and
said nothing. Before the agent starts a step that depends on an earlier one, it reads the earlier result from the
system. If the system does not show it, the agent stops there, says which step did not go through, and does not start
the steps that build on it.

```python
out = tools["create_folder"](path=target)
if not tools["folder_exists"](path=target):          # read it back, do not trust the reply
    return f"I could not create {target}, so I have not moved anything."
for name in files:
    tools["move"](source=name, target=target)
```

As a rule for an agent: "Before a step that depends on an earlier change, read that change back from the system; if
it is not there, stop and say so instead of going on."
