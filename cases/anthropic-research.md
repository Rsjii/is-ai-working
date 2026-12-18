---
title: Anthropic, multi-agent research
company: Anthropic
built: Several agents research a question in parallel
part: agents
status: live
verdict: Working
stuck_at: cost
evidence: company-reported
date: 2025-06-13
source: https://www.anthropic.com/engineering/multi-agent-research-system
added_by: Rudraksh Sharma
---
# Anthropic, multi-agent research

## What was built

The Research feature in Claude. A lead agent plans the work and starts smaller agents that search in parallel. Another agent adds the citations.

## Is it working?

**Working.** It beat a single agent by 90.2% on Anthropic's internal research test, and parallel tool calls cut research time by up to 90% on complex questions. These are internal tests, not results from customers' work.

## Where it got stuck

Multi-agent runs used about 15 times the tokens of a chat. Early versions started 50 agents for simple questions, searched endlessly for sources that did not exist, repeated each other's work and preferred content farms to better sources.

## What fixed it

Clear rules for how many agents a task deserves, detailed instructions for each agent, full tracing in production, saved checkpoints with retries, and gradual rollouts.

## Still open

The lead agent waits for its helpers to finish. The team says agents are not yet good at coordinating with each other in real time.

## Sources

- Anthropic Engineering, 13 June 2025: https://www.anthropic.com/engineering/multi-agent-research-system
