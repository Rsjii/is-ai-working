# The system: do not let a client library send a write again by itself

**For the system behind:** IAW-0001, IAW-0002, IAW-0021 (the change made twice)

Many database and HTTP clients repeat a request when the reply does not come. For a read that is helpful. For a write it can
make the change again, because a lost reply does not mean the change was not made. The agent asked once and cannot see it.

Turn the client's own retries off for writes, or give each request a key that the system behind recognises.

```python
# redis-py: every command is sent once
redis.Redis(host=host, port=port, retry=Retry(NoBackoff(), 0))
```

Then say what is known: "The connection closed before a reply. The entry may have been added: check before trying again."
A plain "error" makes an agent repeat the call.

Check your own server with [`python -m iaw behind`](../ARCHITECTURE.md#behind-the-server).

Seen in: [One request to the Redis MCP server](../results/redis-duplicate-writes/).
