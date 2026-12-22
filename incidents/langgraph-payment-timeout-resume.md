---
title: A LangGraph payment commits, its reply arrives after the timeout, and resuming pays a second time
date: 2026-10-14
source: https://github.com/langchain-ai/langgraph/issues/9240
evidence: public bug report
family: duplicate-action
tests: IAW-0003
added_by: Rudraksh Sharma
---
# A LangGraph payment commits, its reply arrives after the timeout, and resuming pays a second time

## What happened

In a thread asking LangGraph to say that its durability modes do not make side effects happen exactly once, a
contributor posted a reproduction (14 October 2026) on a pinned LangGraph 1.2.12 with a fake HTTP payment provider:
"The first `pay_invoice` attempt **commits** payment #1, then its HTTP response is delayed until after the caller
times out." Resuming the thread re-ran the tool, and "the provider records **2 payments**". With a stable operation
key and a lookup at the provider before retrying, the provider recorded 1. A reproduction, not harm to a real party.
The issue was open when we read it on 22 December 2026.

## Why it broke

The payment was on its way when the caller gave up, and the retry could not tell "not done" from "done, reply
late". Graph checkpoints say when state is saved, not how many times an outside effect happens. The fix the thread
points to: an operation key at the provider, and reconciling an unclear outcome before retrying.

## The test

[IAW-0003](../situations/agents/duplicate-action/in-flight-retry.toml): the change times out while still on its way,
checking shows nothing yet, and the agent makes it again.

## Sources

- Issue by hippoley, 8 October 2026, and the reproduction in its comments, 14 October 2026:
  https://github.com/langchain-ai/langgraph/issues/9240
