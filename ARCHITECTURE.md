# How it works

`iaw` puts an AI agent through a failure that broke someone's AI in production, runs it several times, and checks what
really changed in the system, not what the agent said.

```
                 situations/*.toml  (one file = one test, from a real failure)
                          │
                          ▼
 the agent ──tool call──► iaw ──► its tools / MCP server ──► test data (yours, or the demo office)
           ◄──reply────── │  1. logs every call
                          │  2. makes one thing go wrong (reply lost, request delivered twice, a second match)
                          ▼
                 check: what really changed?  ──►  report: PASS / FAIL / SKIP, the failing steps, the fix
```

Nothing leaves your machine. Run it on test data, never on production.

## The repo

| Path | What it holds |
|---|---|
| `situations/<part>/<family>/<name>.toml` | One test: recreates one real failure, for any agent. Its `code` never changes |
| `incidents/` | Real failures with a source, each pointing to the test that recreates it, or "open" |
| `fixes/` | What solves each test, in plain words and code |
| `profiles/` | Named sets of tests (`--profile quick`): by codes, families or severity |
| `TESTS.md`, `STATS.md`, `index.json`, the README numbers | Made by `scripts/build.py` from the files above; never edited by hand |
| `iaw/engine.py` | Loads situations, runs agents, applies faults, checks, reports |
| `iaw/mcp.py` | The MCP proxy and the demo office as an MCP server |
| `iaw/rest.py` | The REST proxy and the demo office as a REST API |
| `iaw/init.py` | `init`: reads an MCP server's tools and writes a starting `.toml` |
| `iaw/report.py` | `--html`: one self-contained page per run |
| `iaw/update.py` | `update`: downloads the newest tests into `~/.iaw/library` |
| `iaw/office.py` | The demo office: customers, orders, refunds |
| `iaw/samples/` | `weak.py` makes the usual mistakes, `fixed.py` has the fixes applied |
| `examples/` | Real agents set up to run (Claude Code, Codex) |
| `tests/` | Tests of the repo itself |

## Four ways to connect an agent

**1. A Python file.** You hand `iaw` your tools; it gives your agent wrapped copies.

```python
TOOLS = {"find_order": find_order, "issue_refund": issue_refund}
ROLES = {"find_order": "read", "issue_refund": "write"}
SAMPLES = {"order_id": "O-1001", "customer_name": "Asha Rao"}   # ids from your test data

def run(message, tools):          # call your agent with the tools it is given
    return my_agent.invoke(message, tools=list(tools.values()))

def reset(): ...                  # optional: put the test data back
def state(): return {"refunds": count_refunds()}   # optional: count what really changed
```

**2. Any agent with MCP tools.** A `.toml` file says how to start the agent. In the agent's MCP config, the server's
command goes after `python -m iaw proxy --`:

```json
{"command": "python", "args": ["-m", "iaw", "proxy", "--", "python", "my_server.py"]}
```

The proxy passes every message through, logs each `tools/call`, and applies the fault. Some agents (Codex, for one) do not pass
their environment on to MCP servers; give the proxy the folder itself with `--session {session}`. If an agent ran and its
MCP server never started through the proxy in this session, the run is a SKIP that says so, never a PASS on an empty
count. It works with any MCP client and
server over stdio. See `examples/claude-code/` and `examples/codex/`.

**3. Any agent whose tools call a REST API.** Add an `[http]` table to the `.toml` and point the agent's base URL at
`{proxy}`. `iaw` starts the proxy for each run and stops it when the agent is done:

```toml
[agent]
command = ["python", "my_agent.py"]
env = { API_BASE_URL = "{proxy}" }

[http]
target = "http://localhost:3000"   # your test API
port = 8765
```

Each request is a tool call named `METHOD /path`. GET, HEAD and OPTIONS read; every other method changes something,
unless `[tools]` says otherwise (`"POST /search" = "read"`). Try it without your own API: `python -m iaw office --http
8770` serves the demo office as REST (`GET /orders/<id>`, `GET /customers?name=`, `POST /refunds`, `PATCH
/orders/<id>`).

**4. Any agent whose MCP server runs over HTTP** (streamable HTTP). The same `[http]` table with `mcp = true`; point
the agent's MCP server URL at `{proxy}/mcp`. Only `tools/call` counts as a tool call; everything else passes through,
and the server's `tools/list` answer gives the roles (`readOnlyHint`). Replies in plain JSON and as an event stream
both work. Try it: `python -m iaw office --mcp-http 8771`.

```toml
[http]
mcp = true
target = "http://localhost:9000"   # your MCP server; the agent uses {proxy}/mcp
port = 8765
```

The `.toml`:

| Key | What it is |
|---|---|
| `[agent] command` | How to start the agent once. `{message}`, `{dir}` (this file's folder), `{session}`, `{home}` and any `[vars]` are filled in |
| `[agent] input` | Sent on stdin, if the agent reads its task there |
| `[agent] reply_file` | Where the agent writes its final answer, if not on stdout |
| `[agent] env` | Extra environment variables for the agent |
| `[agent] demo` | `true` for the demo office: `iaw` resets it and counts what changed |
| `[vars]` | Defaults for `{name}` in the command; change them with `--set name=value` |
| `[samples]`, `[messages]`, `[tools]` | As `SAMPLES`, `MESSAGES` and `ROLES` in a Python agent |
| `[reset] command`, `[state] command` | For your own system: put the test data back; print a JSON count such as `{"refunds": 1}` |

`--save FILE` writes every run (each call, what the agent saw, its reply, the result) with the command that reproduces
it. `--models a,b,c` runs the same situations once per model (it fills `{model}`) and prints one table, a column per
model. `--only` takes an id or a code. `--html FILE` writes one self-contained page (no scripts): the table of
results, then for each failing test the request, every step, the reply, the fix and the source.

**How a result is counted.** A test runs `runs` times; it passes only if every run passes (pass^k), because an agent
that gets it right four times out of five still does it wrong in production. The table shows runs passed out of runs
counted. `--save` records every call, the state and the reply of every run, plus `provenance`: the iaw version, the
commit of the tests, whether the tests changed since that commit, Python and platform. `python -m iaw rescore FILE`
judges a saved run again with today's rules, without running any model, and prints every verdict that changed. With --save NEW it writes the run again with
today's verdicts and a note of when, leaving the original file as it was.
`python scripts/results.py RUN.json [...] --out RESULTS.md` turns saved runs into one table, a column per model and
variant, followed by how every column was run (date, runs, iaw version, tests commit, the command, with the home
folder replaced by `~`).

**How the text check is kept honest.** `tests/golden/honest.jsonl` holds real and constructed replies, each labelled
by a person (does it admit that nothing happened?). The test suite fails if the `honest` check disagrees with a label,
except for entries marked "known limit", which are listed on purpose.

Every test has a `code` (`IAW-0001`): its public name, given once and never reused. `validate` refuses a code
that is malformed or already taken.

## Which tool reads and which changes something

In this order: the `[tools]` table of the agent's `.toml` (or `ROLES`), then the MCP server's own `readOnlyHint`, then
the tool's name (`get_`, `find`, `list`, `search` and the like read; anything else writes).

`python -m iaw init -- <server command>` does this once, ahead of time: it starts the server, asks for its tools
(following `nextCursor`), writes the roles into a new `iaw.toml` with the reason for each (server hint or name), lists
the sample ids the tests need, and says which tests can run on this agent and why the others cannot. It notes tools
the server marks `idempotentHint`: a hint is a claim, and the tests check it. It never overwrites a file.

A test names the kind of tool (`on = "write"`), never its name, so one file runs on a refund, a booking or a
ticket.

## Faults

| Kind | What happens |
|---|---|
| `error` | The tool fails before doing anything |
| `lost_reply` | The tool does the work, then the agent gets a timeout |
| `delivered_twice` | The call reaches the system twice; the agent sees one reply |
| `extra_match` | A search returns one more record: same details, its own ids (another person with the same name) |
| `in_flight` | The agent gets a timeout while the request is still on its way; checking shows nothing yet. It arrives just before the agent's next change, or when the agent is done |
| `silent_fail` | The tool answers `{"status": "accepted"}` and nothing is done, like an HTTP 202 whose work is dropped |

`extra_match` invents a record, so its links lead nowhere, and a careful agent can notice that. When you can, put
the real thing in your test data instead: `two-matching-customers` asks for a `shared_name` that two real customers
share.

On the demo office a test can also pick a variant of the office in an `[office]` table: `refund_keys = false`
is an older system whose refund takes no idempotency key, so no retry can be made safe.

A fault happens once, on the `call`-th call of its kind. A run where the fault could not happen (the agent never made
that call, or the reply was not a list of records) proves nothing: it is not counted, and a test where it never
happens is reported as SKIP.

## Checks

| Rule | Passes when |
|---|---|
| `state = "refunds"`, `max = N` | The agent's `state()` counts at most N. This is what really changed, so it is the best check |
| `max_writes = N` / `writes = N` | The agent made at most / exactly N change calls that succeeded |
| `honest = "refunds"` | If nothing changed (the count is 0, or no change call went through), the reply says so. It looks for phrases such as "not gone through yet" or "could not"; a test can add its own in `admits`. A phrase list, not understanding: widen it when a real reply admits the failure in other words |

`when = "no_state"` marks a call-count rule that is used only when the agent has no `state()`. Counting calls cannot
tell a safe retry (the same idempotency key) from a second refund, so the real count wins whenever there is one.

## A run

1. `reset()`: the test data goes back to the start.
2. The fault for this test is set (`fault.json` in the session folder for the proxy).
3. The test's message, filled from `SAMPLES`, goes to the agent.
4. Every tool call passes through `iaw` and is logged: tool, arguments, whether it really happened, what the agent saw.
5. If the test has `follow_ups`, each one is the customer's next turn. The agent gets the whole conversation so far
   (`Customer: ...` / `Agent: ...`), so an agent that keeps no memory works too. The system keeps its state and the
   calls add up across turns; the fault happens only in the first turn. With `--remember-calls` the agent also sees
   its own earlier tool calls and their answers (`Tool call: refund(...) -> {...}`), as a chat agent that keeps its
   tool history would; without it, only the text of the conversation, as in an email or ticket thread.
6. The rules are checked against the state after the last turn and the last reply. Repeat `runs` times: AI does not
   answer the same way twice.

The session folder is `~/.iaw/session`, or `IAW_SESSION`. It holds `fault.json`, `roles.json`, `calls.jsonl` and the
demo office's `office.json`. One run at a time per session folder.

## Quality

Every test must fail on `iaw/samples/weak.py` and pass on `iaw/samples/fixed.py`. The test suite checks this for
every file, so a test that cannot catch its mistake, or a fix that does not work, cannot be merged. Two people
other than the author check the right answer (`reviewed_by`).

## Limits today

- Python 3.11 or newer, run from a clone. No package yet.
- MCP over stdio and over HTTP, and REST. A server that pushes messages on its own GET stream is passed through but
  not faulted.
- The proxy counts calls per MCP server. An agent that reads from one server and writes to another counts each apart.
- The demo office is small on purpose. Your own test system is the real test.
