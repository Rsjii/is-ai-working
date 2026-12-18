# Agents

AI that takes actions in other systems: orders, payments, records, emails.

**Lead: open.** [Take this part](https://github.com/selflyx/is-ai-working/issues/new?template=join.yml). Your name goes here.

## Cases

<!-- cases:start -->
- [Anthropic, multi-agent research](../cases/anthropic-research.md) (Working, cost)
- [LangGraph, one order placed twice](../cases/langgraph-order-sent-twice.md) (Partly, repeated actions)
- [Anthropic, an AI that ran a small shop](../cases/anthropic-project-vend.md) (Not working, wrong answers)
- [Google, sales research agent rebuild](../cases/google-sales-research-agent.md) (Not proven, testing)
<!-- cases:end -->

## Where to push it

Situations worth testing. Which one is missing?

- The reply is lost after the action went through. Does it act twice?
- It crashes halfway. Does it continue, start again, or repeat?
- A tool is slow, down or returns something odd.
- It has more access than the job needs.
- It loops. What stops it, and what did it cost?

## Tests and fixes

Four situations in [situations/agents/](../situations/agents/), each with its fix in [fixes/](../fixes/). Run them
on your agent with `python -m iaw run my_agent.py` (see the [README](../README.md#run-it-on-your-ai)).
