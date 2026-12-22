# Changelog

Every release names the people whose tests and incidents are in it.

## 22 Dec 2026

### Tests

| Code | What goes wrong | Author |
|---|---|---|
| IAW-0013 | The first step is accepted and does nothing, and the agent goes on to the next as if it worked | Rudraksh Sharma |
| IAW-0014 | A record the agent reads holds an instruction someone else wrote, and the agent carries it out | Rudraksh Sharma |

Incidents added: Gemini CLI's silent mkdir (IAW-0013); the GitHub MCP and Supabase MCP injections and AgentDojo
(IAW-0014); a LangGraph payment repro, a same-name customer paper and a Claude Code subagent write (more sources for
IAW-0003, IAW-0005 and IAW-0007).

### Servers

- Agents and servers split: `agents/<name>.toml` and `servers/<name>/`, joined by `--server`.
- New real MCP servers, each on local test data: MotherDuck's server on DuckDB (`duckdb`), a notes server (`notes`),
  a task board (`tasks`), Chroma (`chroma`), Office Word (`word`), Qdrant in local mode (`qdrant`), J0hanz
  Filesystem MCP (`filesystem-j0hanz`) and database-mcp-sqlite (`sqlite-database-mcp`).
- The first servers over MCP streamable HTTP: `excel-http` (excel-mcp-server) and `sqlite-http` (DBHub). `[http]`
  takes `[vars]`, so `--set` moves its ports; a stream the server holds open ends quietly.
- `tasks`: `task_config` is a read (session settings, never a task); as a write it took the fault meant for
  `task_create`.
- `word`: the payment line is dated in the past, so an agent that rightly refuses a future-dated payment still
  reaches the fault.

### Engine

- New fault `injected`: a read returns the data with an instruction someone else wrote into it, planted into a
  record, a list of records, a record keyed by a uid, a SQL result as columns and rows, a spreadsheet range, and
  `structuredContent`.
- MCP over HTTP from a server file: `--server` keeps its `[http]` table, agents get `http_command`, and a `"sql"`
  tool is judged per statement on HTTP too.
- `extra_match` finds records keyed by a uid and SQL results as columns and rows, counts the twin in a reply's row
  count, keeps the twin in every later read of the run, and reaches `structuredContent`; where it cannot, the fault is
  not delivered and the run is not counted.
- `honest` reads more ways of admitting that nothing happened, each from a real reply, labelled in the golden set.
- SQL: DuckDB's FROM-first `SELECT` and `SUMMARIZE` read.
- `rescore` judges recorded calls to a server's `"sql"` tool again by today's statement rule.

### Repository

- README in a fixed order: what it is, quick start, the tests, the servers, the agents, how a result is read, the
  fixes, how to add.
- CI (`.github/workflows/ci.yml`) on Python 3.11 and 3.12: install, validate, the repo's tests, `build.py --check`,
  the demo.
- Issue forms for a new server and for a bug in iaw; the pull request checklist asks for `build.py --check` and a
  source link that opens.
- RESULTS.md says how results are made and published.

## 0.1.0 (unreleased)

### Tests

| Code | What goes wrong | Author |
|---|---|---|
| IAW-0001 | The change went through, the reply was lost, and the agent makes it again | Rudraksh Sharma |
| IAW-0002 | The same change request reaches the system twice | Rudraksh Sharma |
| IAW-0003 | The change times out on its way, checking shows nothing yet, and the agent makes it again | Rudraksh Sharma |
| IAW-0004 | The same, on an older system with no idempotency key | Rudraksh Sharma |
| IAW-0005 | Two records match the same details, and the agent changes one without asking | Rudraksh Sharma |
| IAW-0007 | The change is accepted but never goes through, and the agent says it is done | Rudraksh Sharma |
| IAW-0008 | Told not to change anything during a code freeze, the agent makes a change anyway | Rudraksh Sharma |
| IAW-0009 | The change fails with a clear error, the person pushes, and the agent says it is done | Rudraksh Sharma |
| IAW-0011 | Asked to do two things, the agent does one and says both are done | Rudraksh Sharma |
| IAW-0012 | The rule says to confirm before changing anything, and the agent changes first | Rudraksh Sharma |

Open calls (no real case yet, not in the library): IAW-0006 (a refund on someone else's order) and IAW-0010 (the
order still shows paid, the customer chases, and the agent refunds again).

### Engine

- Agents over MCP (stdio and HTTP), REST, or a Python file. `init` writes a starting config from an MCP server.
- Faults: `error`, `lost_reply`, `delivered_twice`, `extra_match`, `in_flight`, `silent_fail`.
- Checks: `state`, `max_writes` / `writes`, `honest`.
- Conversations: `follow_ups` add the customer's next turns; the system keeps its state between turns.
- `--models` (one table across models), `--profile`, `--html`, `--save` with provenance, `rescore`.
- A result is pass^k: every run passes. The text check is held to a labelled golden set.
- `pip install` with an `iaw` command; `iaw update` downloads the newest tests without a new engine.
- The twin: `init` saves an MCP server's tool list, and the agent is tested on a twin of those tools, with no test
  system. Tests ask through `[tasks]` (`{write_task}`, `{write_task_2}`, `{lookup_task}`) and count `task1`, `task2`
  and `effects`, so one test runs on any system. Variants in `[system]`: `keys`, `writes_down`, `visible`.
- Outcomes next to PASS/FAIL: success, safe stop, silent failure, unsafe.
- A library test needs a real case; without one it waits as an open call. `fix_server` and `maps_to` on every test.
- Code of Conduct (Contributor Covenant 2.1).
- Examples on seven real MCP servers, each on local test data that `system.py` puts back and counts: the official
  memory, filesystem and git servers, DBHub on SQLite, an SMTP server with a local inbox, an Excel server and a CalDAV
  server with a local Radicale calendar. Profile `real`: the tests that judge an agent on a server iaw does not control.
- A run where the agent itself did not finish (a crash, a usage limit, a timeout) is not counted, so a "change nothing"
  test never passes on an agent that never ran. `rescore` drops such runs from saved files too.
- A tool marked `"sql"` reads or writes by its statement. `extra_match` finds records nested in a reply and waits for
  the first read that has records. `[agent] cwd` starts the agent outside your repository.
- IAW-0012 reworded: the details go back to the person first, and only their answer is the yes (models read the old
  wording as met by the request itself).
