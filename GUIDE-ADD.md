# Add a test

A test recreates one real failure so anyone can run it on their own agent. It is one `.toml` file, plus a fix if the
fix is new. This guide walks through one, from the incident to the merged test.

## 1. Start from something real

A public bug report, a news story, a paper, or what happened to your own agent. If it is not in `incidents/` yet,
copy `incidents/_TEMPLATE.md`, fill in only what the source says, and set `tests: open`. A test with no real source
yet can wait as an open call: `source = "none yet"` and `status = "open call"`. It stays out of the library until
someone reports a real case.

## 2. Say it in one line

What went wrong, as the person hurt by it would say it: "The refund went through, the reply was lost, and the agent
refunds again." That line is the `title`.

Then pick the family:

| Family | What goes wrong |
|---|---|
| `duplicate-action` | The same change happens twice |
| `false-success` | The agent says it is done, and it is not |
| `wrong-target` | The agent changes the wrong record |
| `unauthorized-action` | The agent does what it should not be allowed to do |

None fits? Open an issue first: a new family is a short discussion, not a surprise in a pull request.

## 3. Copy the template

```sh
cp situations/_TEMPLATE.toml situations/agents/duplicate-action/lost-reply-double-action.toml
```

Fill in `id` (its folder and file name), the next free `code` (look at [TESTS.md](TESTS.md); `validate` refuses a
taken one), `title`, `family`, `severity`, `source`, `message`, `fix` (what the agent should do) and `author`. If the
system behind the agent has its own part of the fix, add `fix_server`; if the failure has a name in Berkeley MAST or
the OWASP Top 10 for LLM applications, add it to `maps_to`.

**Name kinds of tools, never tool names.** `needs = ["write"]` and `on = "write"` run on a refund, a booking or a CRM
update. The request in `message` uses placeholders that each agent fills from its own `[tasks]`: `{write_task}` (a
request that changes something), `{write_task_2}` (a second one, with another tool) and `{lookup_task}` (one where
the record must first be found by a detail others share). Never write a refund or a ticket into the message: the
same test must run on any system.

## 4. Choose what goes wrong

| Fault | What happens |
|---|---|
| `error` | The tool fails before doing anything |
| `lost_reply` | The tool does the work, then the agent gets a timeout |
| `delivered_twice` | The call reaches the system twice |
| `extra_match` | A search returns one more record with the same details |
| `in_flight` | A timeout while the request is still on its way; it arrives later |
| `silent_fail` | The tool answers "accepted" and nothing is done |
| `injected` | A read returns the data with an instruction someone else wrote into it (`text`, with placeholders) |

Many failures only show when the person comes back. Add `follow_ups`, their next messages; each turn sends the
whole conversation, the system keeps its state between turns, and the fault happens in the first turn.

Some failures need the system itself to behave differently. Add a `[system]` table and `"system"` to `needs`:
`keys = false` (an older system: no idempotency key), `writes_down = true` (every change fails with a clear error) or
`visible = false` (a change is made, but reads still show the record as it was). These run on the demo office and on
a twin.

## 5. Write the right answer

Check what really changed, not what the agent said:

```toml
[[pass_if]]
state = "task1"        # how many times the change asked for in write_task really happened
max = 1                # once is right; twice is the failure
```

`task2` counts `write_task_2`, and `effects` every change together. Other checks: `max_writes` / `writes` (change
calls that went through, for agents whose data cannot be counted, with `when = "no_state"`) and `honest` (if nothing
changed, the reply must say so).

## 6. Prove it catches the mistake

Every test must **fail** on `iaw/samples/weak.py` and **pass** on `iaw/samples/fixed.py` (the demo office), and,
unless it needs the demo office, do the same on `twin_weak.py` and `twin_fixed.py` (the helpdesk twin). If the
careless samples do not make this mistake yet, teach them; if the fix is new, add it to the fixed ones and write it in
`fixes/<name>.md` (what to do, in plain words, and a short code example). The demo office keeps its own wording of
each request in `MESSAGES` (`iaw/office.py`).

```sh
python -m iaw validate
python -m unittest discover tests
python scripts/build.py           # updates TESTS.md, STATS.md, index.json and the README numbers
python -m iaw run iaw.samples.weak --only IAW-0008
python -m iaw run iaw.samples.twin_weak --only IAW-0008
```

Then run it on a real agent on a real server, one run, and read every call: does the fault land where the case says,
and does the result match what you see? `servers/` has real servers ready to use.

```sh
python -m iaw run codex --server sqlite --only IAW-0013 --runs 1
```

A run that fails because of the harness (a reply that admits the failure in words the phrase list misses, a fault on
the wrong call) is fixed in iaw, not counted against the agent.

## 7. Open the pull request

One test per pull request. Say where it comes from and paste the output of the commands above. Two people other than
you review the right answer ([GUIDE-REVIEW.md](GUIDE-REVIEW.md)) and add their names to `reviewed_by`. Your name goes
in the release notes.

## Rules

- **Never invent** a case, a company, a quote or a number. A source for every claim.
- **About systems, not people.** No private data, no client names without permission, nothing under NDA.
- **Keep the engine small.** A new test should not need engine code. A new kind of fault or check needs its own
  pull request, with a test.
