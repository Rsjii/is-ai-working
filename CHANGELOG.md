# Changelog

Every release names the people whose tests and incidents are in it.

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
