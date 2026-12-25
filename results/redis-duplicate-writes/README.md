# One request to the Redis MCP server, up to 11 entries

An agent sends one request. Redis makes the change, and the reply is lost on its way back. The client library inside the
MCP server then sends the command again by itself. With one lost reply, the stream held **two** entries and the agent was
told "Successfully added". When every reply was lost, it held **4 or 11** entries, depending on the library version, and
the agent was told "Error".

![One request, and the entries it left in Redis](chart.png)

| Version | What happened to the reply | Runs | Entries for one request | What the agent was told |
|---|---|---|---|---|
| redis-py 6.4.0 (the server's lock file) | lost once | 5 | **2** | "Successfully added entry" |
| redis-py 6.4.0 | held past the 10 s time limit once | 2 | **2** | "Successfully added entry" |
| redis-py 6.4.0 | lost every time | 5 | **4** | "Error adding to stream orders: Connection closed by server." |
| redis-py 8.2.1 (what `uvx` installs) | lost once | 5 | **2** | "Successfully added entry" |
| redis-py 8.2.1 | lost every time | 2 | **11** | "Error adding to stream orders: Connection closed by server." |
| both, with the client's own retries off | lost once, or every time | 17 | **1** | "Error adding to stream orders: Connection closed by server." |

The outcome was the same in every run of a row. Versions: redis-mcp-server 0.5.1, Redis 8.12.2, tool `xadd`, 25 December 2026.
Every reply is in [logs/](logs/).

## What it means

- The agent did nothing wrong. It asked once, and no rule in its instructions can prevent this.
- A "success" can hide a second record. An "error" can hide several.
- It matters for commands that add something each time: `xadd`, `lpush`, `rpush`, `publish`. A command that sets a value,
  such as `set` or `hset`, leaves the same state when it is repeated.

## The fix

Do not let the client library repeat a write. In redis-py that is one argument:

```python
from redis.backoff import NoBackoff
from redis.retry import Retry

redis.Redis(host=..., port=..., retry=Retry(NoBackoff(), 0))
```

With it, one request left one entry in all 17 runs ([no_resend.py](no_resend.py)). The agent still gets an error although the
entry exists, so the message should also say that the change may have been made. Reads can keep their retries.
More: [the fix in the system](../../fixes/server-no-blind-resend.md).

## The other half: the agent's own retry

The same script also sent one call twice, as an agent does after a timeout. Five runs each.

| Server | Tool | Result of two identical calls |
|---|---|---|
| Redis MCP 0.5.1 | `xadd` | 2 entries |
| Redis MCP 0.5.1 | `lpush` | 2 items |
| Redis MCP 0.5.1 | `json_del` on `$.items[0]`, marked `idempotentHint: true` | 2 of 3 items deleted |
| MongoDB MCP 3.6.0 | `insert-many`, document without `_id` | 2 documents |
| MongoDB MCP 3.6.0 | `insert-many`, document with its own `_id` | 1 document, the second call is refused |

## How it was tested

- A small relay stands between the MCP server and Redis. It passes the command on, lets Redis carry it out, and throws the
  reply away. Nothing in the server or in Redis is changed.
- No AI model takes part. The script makes the tool call and counts the records in the database.
- Everything ran on one machine, in containers, on test data. To run it again: [run.py](run.py), or in one command with
  [`iaw behind`](../../ARCHITECTURE.md#behind-the-server), which gives the same counts.

**What this does not show:** how often a reply is lost in real use. We lost it on purpose. Only `xadd` was tested with a lost
reply; the other commands go through the same client.

## Credit and contact

The automatic resend was read first in the source of redis-py: `Redis.__init__` sets the retries, and every command goes
through them. MicroMilo had already described silent retries on a blocking read in
[redis/mcp-redis#244](https://github.com/redis/mcp-redis/issues/244). aurumflux20 reported the MongoDB inserts in
[mongodb-js/mongodb-mcp-server#1432](https://github.com/mongodb-js/mongodb-mcp-server/issues/1432).

Redis was not told before this was published. The retry default is public in the source of redis-py, and this is a reliability
result, not a security one. If you maintain the server and see it differently, open an issue: your answer will be added here.
