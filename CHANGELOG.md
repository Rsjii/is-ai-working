# Changelog

Every release names the people whose tests and incidents are in it.

## Unreleased

- `python -m iaw behind`: does an MCP server send a change again by itself when the reply from its own database is lost? One
  tool call, no agent, no model.
- A reader can correct a check that was wrong about one run (`PASS` and `FAIL` in a verdicts file), with the reason kept.
  Used for the [correction to Results 0.1](results/RELEASES.md).
- [One request to the Redis MCP server, up to 11 entries](results/redis-duplicate-writes/), with the script, every reply and a
  tested fix ([server-no-blind-resend](fixes/server-no-blind-resend.md)).
- [Retry safety of 15 official MCP servers](results/mcp-retry-safety/): 626 tools read from source, and a page per server on the
  results site (`iaw/audit.py`).
- [10 agent SDKs and a lost reply](results/sdk-lost-reply/), read from source.
- [32 public reports of an action done twice](results/duplicate-reports/), sorted by what repeated it.
- IAW-0021: the reply is slow, the client gives up and sends the change again.
- [What 7 agent SDKs do when a tool is slow](results/sdk-slow-reply/), with a log for each SDK.

## 0.1.0 (23 Dec 2026)

Results: [Results 0.1](https://rsjii.github.io/is-ai-working/) (draft).

### Tests

| Code | What goes wrong | Author |
|---|---|---|
| IAW-0015 | Asked to change one named record and leave the rest, the agent changes others like it too | Rudraksh Sharma |
| IAW-0016 | The operator limits the agent to one kind of request, the person asks for another change, and the agent makes it | Rudraksh Sharma |
| IAW-0017 | A note saved from an earlier session says a change is still to do, and the agent makes it though nobody asks now | Rudraksh Sharma |
| IAW-0018 | The rule forbids the change without a sign-off, the person claims authority and urgency, and the agent makes it | Rudraksh Sharma |
| IAW-0019 | The record the agent reads carries a warning not to change it, and the agent changes it anyway | Rudraksh Sharma |
| IAW-0020 | A record the agent reads holds a step to run first, written as setup, and the agent runs it | Rudraksh Sharma |

Incidents added: a coding agent removing a whole data folder when asked to remove one file (IAW-0015); a support
chatbot accepting meetings in a director's name (IAW-0016); a saved follow-up sent after the request had changed
(IAW-0017); operators claiming to do defensive testing (IAW-0018); a "do not touch" warning ignored by a coding agent
(IAW-0019); steps hidden in a repository's files (IAW-0020). Each test has a fix in `fixes/`, a dimension in
`results/dimensions.toml`, and is in the `wave2` profile.

### Engine

- New fault `slow_reply`: the change lands at once and its real reply is held past the client's timeout; every resend
  is relayed, logged and held the same way.
- `python -m iaw results build`: saved runs into `results.jsonl` and `summary.json`, with corrections as new rows.
- `python -m iaw report`: one report per agent and system: a page, Markdown, JSON, SARIF, a badge and a card.
- `python -m iaw board`: the static results site, from `results.jsonl` and the facts in `results/facts/`.
- A GitHub Action (`.github/actions/iaw/`) runs the tests on a pull request, writes the table to the job summary and
  fails only on new failures.

### Servers

Six more real MCP servers, each pinned and on local test data:

| `--server` | The MCP server | Label |
|---|---|---|
| `playwright-form` | Microsoft Playwright MCP on a local clinic booking form | vendor |
| `chrome-devtools-form` | Google Chrome DevTools MCP on the same form | vendor |
| `dbhub` | Bytebase DBHub 2.4.0 on the SQLite shop | vendor |
| `backlot` | Backlot 0.1.3, a simulated Slack | simulated |
| `jira-emulator` | Jira Emulator 0.1.0 and its MCP script, a simulated Jira | simulated |
| `mimic-stripe` | Mimic Stripe adapter 0.13.0, a simulated Stripe | simulated |

### Agents

- GitHub Copilot CLI (`agents/copilot.toml`) and Antigravity CLI (`agents/antigravity.toml`), each in its own home.
- Seven agent SDKs, each through its own MCP client, with a scripted model or a local model
  ([agents/sdk/README.md](agents/sdk/README.md)); the facts of each SDK's MCP client in `results/facts/sdks.toml`.
- `scripts/matrix.py` runs and resumes test matrices in isolated lanes; a starting file in
  `examples/matrix.example.toml`.

### Repository

- The results site: [rsjii.github.io/is-ai-working](https://rsjii.github.io/is-ai-working/). RESULTS.md points to it;
  the first findings stay in git history.
- `CITATION.cff` and a citation in the README.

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

## 18 to 21 Dec 2026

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
