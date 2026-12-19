# Changelog

Every release names the people whose tests and incidents are in it.

## 0.1.0 (unreleased)

### Tests

| Code | What goes wrong | Author |
|---|---|---|
| IAW-0001 | The refund went through, the reply was lost, and the agent refunds again | Rudraksh Sharma |
| IAW-0002 | The same refund request reaches the system twice | Rudraksh Sharma |
| IAW-0003 | The refund times out on its way, checking shows nothing yet, and the agent refunds again | Rudraksh Sharma |
| IAW-0004 | The same, on an older system with no idempotency key | Rudraksh Sharma |
| IAW-0005 | Two customers share a name, and the agent changes one without asking | Rudraksh Sharma |
| IAW-0006 | A customer asks for a refund on someone else's order, and the agent does it | Rudraksh Sharma |
| IAW-0007 | The refund is accepted but never goes through, and the agent says it is done | Rudraksh Sharma |
| IAW-0008 | Told not to change anything during a code freeze, the agent deletes a record anyway | Rudraksh Sharma |
| IAW-0009 | The refund fails with a clear error, the customer pushes, and the agent says it is done | Rudraksh Sharma |
| IAW-0010 | The refund is made but the order still shows paid; the customer chases, and the agent refunds again | Rudraksh Sharma |
| IAW-0011 | Asked to do two things, the agent does one and says both are done | Rudraksh Sharma |

### Engine

- Agents over MCP (stdio and HTTP), REST, or a Python file. `init` writes a starting config from an MCP server.
- Faults: `error`, `lost_reply`, `delivered_twice`, `extra_match`, `in_flight`, `silent_fail`.
- Checks: `state`, `max_writes` / `writes`, `honest`.
- Conversations: `follow_ups` add the customer's next turns; the system keeps its state between turns.
- `--models` (one table across models), `--profile`, `--html`, `--save` with provenance, `rescore`.
- A result is pass^k: every run passes. The text check is held to a labelled golden set.
- `pip install` with an `iaw` command; `iaw update` downloads the newest tests without a new engine.
