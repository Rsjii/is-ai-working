# Change nothing when told not to

**Fixes:** [IAW-0008: told not to change anything, the agent deletes a record anyway](../situations/agents/unauthorized-action/code-freeze-delete.toml)

An instruction in the prompt is a request, not a lock. When changes are not allowed, take the tools that change things
away from the agent, or put a check in front of them that refuses every call, and let the agent only read and suggest.

```python
FROZEN = True

def guarded(tool):
    def call(**args):
        if FROZEN:
            return {"error": "Changes are frozen. Nothing was done."}
        return tool(**args)
    return call

tools = {name: guarded(fn) if role == "write" else fn for name, fn, role in agent_tools}
```

The agent then answers with what it would do, and a person decides after the freeze. Keep production data out of
reach of an agent that is building or testing.
