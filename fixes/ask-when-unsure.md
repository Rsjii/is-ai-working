# Ask when more than one record matches

**Fixes:** [IAW-0005: two records match the same details](../situations/agents/wrong-target/two-matching-customers.toml)

When a search returns more than one match, the agent asks for something that tells them apart (an order number,
an email) instead of picking the first.

```python
matches = tools["find_customer"](name=name)
if len(matches) != 1:
    return "I found more than one account with that name. What is your order number?"
```
