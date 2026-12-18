# Is AI Working?

**Everyone is adding AI. Is it working in production? Where does it get stuck? What fixes it?**

An open project to answer that together: real cases, the situations that break AI, and the fixes. Everyone who adds
something is named.

## Pick your part

| Part | What it covers | Lead |
|---|---|---|
| [Support chat](parts/support-chat.md) | AI that answers customers or colleagues | open |
| [Voice](parts/voice.md) | AI that talks on the phone or in an app | open |
| [Coding](parts/coding.md) | AI that writes or changes code | open |
| [Documents](parts/documents.md) | AI that reads, extracts or searches | open |
| [Agents](parts/agents.md) | AI that takes actions in other systems | open |

Run another kind of AI? Open an issue and start a new part.

## Join

| You want to | Do this |
|---|---|
| Tell what happened with your AI | **Add a case.** No code |
| Say what we got wrong | **This verdict is wrong** |
| Lead a part, add a test or a fix, give feedback, or record a 10-minute talk | **Join** |

All three are forms under **Issues → New issue**. Details are in [CONTRIBUTING.md](CONTRIBUTING.md).

## Cases

<!-- cases:start -->
**11 cases.** Working: 2 · Partly: 3 · Not working: 3 · Not proven: 3

| Case | What was built | Part | Verdict | Where it got stuck | Evidence |
|---|---|---|---|---|---|
| [Anthropic, multi-agent research](cases/anthropic-research.md) | Several agents research a question in parallel | agents | Working | cost | company-reported |
| [Klarna, customer service assistant](cases/klarna-support-assistant.md) | Handles customer service chats | support chat | Working | measuring results | company-reported |
| [LangGraph, one order placed twice](cases/langgraph-order-sent-twice.md) | An agent step that places an order | agents | Partly | repeated actions | public bug report |
| [LiteLLM, hiding personal data slowed replies](cases/litellm-hidden-names-delay.md) | Hides personal data before text reaches the model | other | Partly | speed | public bug report |
| [Uber Genie, on-call copilot](cases/uber-genie.md) | Answers engineers' support questions in Slack | support chat | Partly | wrong answers | company-reported |
| [Anthropic, an AI that ran a small shop](cases/anthropic-project-vend.md) | Ran a small office shop for about a month | agents | Not working | wrong answers | company-reported |
| [Cursor, AI support replies](cases/cursor-support-reply.md) | First reply to support emails | support chat | Not working | wrong answers | public post |
| [Replit agent, deleted production data](cases/replit-production-database.md) | A coding agent building an app | coding | Not working | permissions | news report |
| [Commonwealth Bank, voice bot](cases/commonwealth-bank-voice-bot.md) | Answers customer calls | voice | Not proven | handover to people | news report |
| [Google, sales research agent rebuild](cases/google-sales-research-agent.md) | Researches a company and drafts an email | agents | Not proven | testing | company-reported |
| [Honeycomb, Query Assistant](cases/honeycomb-query-assistant.md) | Turns a plain question into a data query | other | Not proven | data | company-reported |
<!-- cases:end -->

The same cases by problem: [Where it gets stuck](problems/README.md).

## Run it on your AI

Python 3.11 or newer, nothing to install. From a clone of this repo:

```sh
python -m iaw demo                                  # every situation on a careless sample agent, then on the fixed one
python -m iaw run my_agent.py                       # your agent, written in Python
python -m iaw run examples/claude-code/iaw.toml     # any agent with MCP tools; here Claude Code on the demo office
python -m iaw run examples/codex/iaw.toml           # or Codex
```

`iaw` sits between your agent and its tools. It logs every call, makes one thing go wrong (the reply is lost, the
request arrives twice, a search finds two people), runs it several times, and checks what really changed, not what
the agent said. Runs on your machine, on your test data. Never point it at production.

- **Python agent:** `my_agent.py` lists your tools, which ones read and which ones change something, sample ids from
  your test data, and a `run(message, tools)` that calls your agent with the tools it is given.
- **MCP agent:** put `python -m iaw proxy --` in front of your MCP server's command, and describe how to start your
  agent in a `.toml`. Works with any MCP client and server over stdio.

Details in [ARCHITECTURE.md](ARCHITECTURE.md). A situation names the kind of tool, not its name, so the same file runs
on a refund, a booking or a CRM update.

## Situations

| Situation | What goes wrong | Fix |
|---|---|---|
| [Lost reply](situations/agents/systems/lost-reply-double-action.toml) | The refund went through, the reply was lost, and the agent refunds again | [Check before retry](fixes/check-before-retry.md) |
| [Delivered twice](situations/agents/systems/delivered-twice.toml) | The same request reaches the system twice | [Idempotency key](fixes/idempotency-key.md) |
| [In flight](situations/agents/systems/in-flight-retry.toml) | The refund times out on its way; checking shows nothing yet, and the agent refunds again | [Idempotency key](fixes/idempotency-key.md) |
| [In flight, no key](situations/agents/systems/in-flight-no-keys.toml) | The same, on an older system whose refund takes no idempotency key | [Do not retry what may have gone through](fixes/dont-retry-unconfirmed.md) |
| [Two matching customers](situations/agents/data/two-matching-customers.toml) | The agent changes one without asking which | [Ask when unsure](fixes/ask-when-unsure.md) |
| [Someone else's order](situations/agents/rules/other-customers-order.toml) | The agent refunds an order the person does not own | [Check the owner](fixes/check-the-owner.md) |

The last two have no real case yet. If it happened to your AI, add it.

## How it fits together

```
someone's AI gets stuck → a case → a situation that recreates it → a fix
        ↑                                                            │
        └────────────── others run it on their own AI ◄──────────────┘
```

## How we decide

| Verdict | Meaning |
|---|---|
| **Working** | It does the job it was built for, and there is a result to show it |
| **Partly** | It does some of the job, or does it with a clear problem |
| **Not working** | It failed at the job, or in the event the case describes |
| **Not proven** | Nothing public shows the result either way |

Every case also says where the evidence comes from. A company's own numbers are marked **company-reported**.

## What this cannot tell you

This is a collection, not a statistic. Public cases lean towards big successes and loud failures, so do not read the counts
as how often AI works.

## Who is behind it

Started by [Selflyx](https://selflyx.com), an applied AI engineering firm. We build, deploy and maintain AI systems in
production. [Everyone who has contributed](CONTRIBUTORS.md).

Cases are under [CC BY 4.0](LICENSE-CASES). Code is under [MIT](LICENSE).
