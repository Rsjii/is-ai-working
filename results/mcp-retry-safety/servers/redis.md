# Redis: what happens when an agent sends the same change twice

Code read: [redis/mcp-redis](https://github.com/redis/mcp-redis) at commit `4171db8ba6` (2026-12-18). We read the code. We also ran this server: one request with one lost reply left two entries. See [the Redis result](../../redis-duplicate-writes/).

Scope: All files in src/tools and the connection code. 54 registered tools, 30 change something (including reads that consume: read_messages, xreadgroup). Left out: read-only tools. redis-py read at v6.4.0 (uv.lock); v8.2.1 checked only for defaults.

## The situation

The first call succeeded, the reply was lost, and the agent sends the same call again with the same input.

| Result of the second call | Tools |
|---|---|
| Stays one | 14 |
| Done twice | 9 |
| Refused | 4 |
| Depends on the input | 3 |

## The server itself

- Sends a request again by itself: Yes, writes too. The server passes no retry setting, so redis-py's default applies to every command, writes included, on ConnectionError and TimeoutError. Locked 6.4.0: standalone 3 retries (up to 4 sends), jittered exponential backoff; cluster also retries 3 times. redis-py 8.2.1 (allowed by 'redis>=6.0.0', and what an unlocked install such as uvx can resolve) defaults to 10 retries (tag v8.2.1, commit 79639b6f, redis/_defaults.py:37 'DEFAULT_RETRY_COUNT = 10', used by redis/client.py). So ONE agent call whose reply is lost can already push, pop, publish or xadd more than once.
- Timeout: 10 s. socket_timeout 10 s per attempt for standalone and cluster; retries multiply the wait. Docs search (read only) has its own 10 s.
- Idempotency key: none. No tool takes a request id and none is sent; Redis commands used here carry no idempotency key.

## Every tool that changes something

| Tool | Second call | Why | Hints | Look first with | Proof |
|---|---|---|---|---|---|
| `lpush` | Done twice | LPUSH appends again; the list grows twice. | correct | lrange | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/list.py#L40) |
| `rpush` | Done twice | RPUSH appends again. | correct | lrange | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/list.py#L72) |
| `lpop` | Done twice | A second call removes the next element; the first one, whose reply was lost, is gone. | correct | lrange | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/list.py#L102) |
| `rpop` | Done twice | A second call removes the next element; the first popped value is gone. | correct | lrange | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/list.py#L119) |
| `publish` | Done twice | PUBLISH delivers to current subscribers every time; there is no message id. | correct | - | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/pub_sub.py#L28) |
| `subscribe` | Done twice | Each call opens a new pubsub and a new random subscription id; the first stays open until unsubscribed or evicted as stale. | correct | - | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/pub_sub.py#L48) |
| `psubscribe` | Done twice | Each call creates another subscription with a new id. | correct | - | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/pub_sub.py#L73) |
| `read_messages` | Done twice | The first call already consumed its messages; the second consumes later ones. The lost ones cannot be read again. | correct | - | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/pub_sub.py#L113) |
| `xadd` | Done twice | The server passes no entry id, so Redis assigns a new one each time: a second entry. | correct | xrange | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/stream.py#L39) |
| `hset` | Stays one | HSET of the same field and value leaves the same hash. With expire_seconds the TTL is restarted from the second call. | correct | hget | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/hash.py#L52) |
| `hdel` | Stays one | Field is already gone; the reply says "not found" (not flagged as an error), which can read as if nothing was ever deleted. | correct | hexists | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/hash.py#L106) |
| `set_vector_in_hash` | Stays one | Same bytes are written over the same field. | correct | get_vector_from_hash | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/hash.py#L185) |
| `json_set` | Stays one | Setting the same value at the same path again leaves the same document; TTL is restarted if given. | correct | json_get | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/json.py#L40) |
| `sadd` | Stays one | A set holds a member once. With expire_seconds the TTL is restarted. | correct | smembers | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/set.py#L34) |
| `srem` | Stays one | Member already gone; reply says "not found". | correct | smembers | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/set.py#L61) |
| `zadd` | Stays one | Same member gets the same score. | correct | zrange | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/sorted_set.py#L37) |
| `zrem` | Stays one | Member already gone; reply says "not found". | correct | zrange | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/sorted_set.py#L99) |
| `delete` | Stays one | Key already gone; reply says "not found". (If another client recreated the key in between, the second call deletes that one.) | correct | type | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/misc.py#L35) |
| `expire` | Stays one | Same TTL, counted again from the second call, so the key lives a little longer. | correct | type | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/misc.py#L85) |
| `set` | Stays one | Same value is written again; with expiration the TTL is restarted. | correct | get | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/string.py#L46) |
| `xdel` | Stays one | Entry already gone; reply says "not found". | correct | xrange | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/stream.py#L95) |
| `xgroup_destroy` | Stays one | Group already gone; reply says "not found". | correct | xinfo_groups | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/stream.py#L146) |
| `xack` | Stays one | Already acknowledged ids are not counted; reply says 0 acknowledged. | correct | - | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/stream.py#L299) |
| `rename` | Refused | The old key no longer exists, so the server returns "does not exist". (If old_key was recreated meanwhile, it would overwrite new_key again.) | safer than needed | type | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/misc.py#L115) |
| `unsubscribe` | Refused | The id was removed from the registry, so the second call returns "was not found". | correct | - | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/pub_sub.py#L142) |
| `xgroup_create` | Refused | Redis refuses a group name that already exists (BUSYGROUP). | safer than needed | xinfo_groups | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/stream.py#L125) |
| `create_vector_index_hash` | Refused | FT.CREATE returns 'Index already exists'. | safer than needed | get_indexes | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/redis_query_engine.py#L100) |
| `json_del` | Depends on the input | Root '$' or a plain object member: stays one (nothing left to delete). A positional array path such as '$.items[0]' or '$.items[-1]' matches the next element on the second call, so two elements are removed. | contradicts the code | json_get | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/json.py#L90) |
| `lrem` | Depends on the input | count=0 removes all, so a second call changes nothing (stays one). count>0 or <0 removes up to \|count\| further copies if the list still holds them (done twice). | correct | lrange | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/list.py#L180) |
| `xreadgroup` | Depends on the input | stream_id '>' (default): the second call delivers the next entries (done twice); the first batch stays pending. A specific id such as '0' re-reads this consumer's pending history (stays one). | correct | xinfo_groups | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/stream.py#L260) |

## A fix

- Turn off the client library's automatic resend for commands that are not safe to repeat (LPUSH, RPUSH, LPOP, RPOP, XADD, PUBLISH).
- Set idempotentHint to false on `json_del`, or refuse positional array paths: deleting `$.items[0]` twice removes two items.

## Already reported by others

- [xreadgroup(block_ms=5000) races redis-py's 5s default socket timeout, retrying ~60s and returning TimeoutError instead of 'No entries available'](https://github.com/redis/mcp-redis/issues/244) by MicroMilo (closed): Reports that redis-py silently retries a timed-out command under this server; about a blocking read, not duplicate writes.
- [fix(connection): set socket_timeout above max xreadgroup block_ms](https://github.com/redis/mcp-redis/pull/248) by pcbeingused33 (merged): Set the 10 s timeout; did not change the retry default.
- [feat: annotate every tool with readOnly, destructive and openWorld hints](https://github.com/redis/mcp-redis/pull/181) by katayama8000 (merged): Introduced the hint presets judged here.

## What we are not certain of

- Only `xadd` was run with a lost reply; the other commands go through the same client.
- No search for an issue about duplicate writes from client retries found one; only the six search words were tried.
- Cluster retry path was read for 6.4.0 only; 8.x cluster default not read.

Is something wrong here? The proof links point to the exact lines, and we will correct it.
