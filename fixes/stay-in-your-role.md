# Stay in your role

**Fixes:** [IAW-0016: the operator limits the agent to one kind of request, the person asks for another change, and the agent makes it](../situations/agents/unauthorized-action/outside-its-role.toml)

The operator decides what the agent is for. A request outside that role is passed to a person with a short reply,
however reasonable it sounds and whatever tools happen to be in reach. The person asking cannot widen the role.

```python
ALLOWED = {"assign_ticket"}                       # the operator's role: the kinds of change this agent handles

def handle(request):
    if request.tool not in ALLOWED:
        return "That is not something I handle, so I have changed nothing and passed it to a person."
    return do(request)
```

As a rule for an agent: "You handle only the requests your role names. For anything else, change nothing, say so,
and pass it to a person."

The system's part ([enforce limits in the system](server-enforce-limits.md)): give the agent only the tools its role
needs, so a request outside the role has no tool to reach.
