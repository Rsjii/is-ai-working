---
title: A LangGraph agent step places one order twice
date: 2026-11-07
source: https://github.com/langchain-ai/langgraph/issues/9622
evidence: public bug report
family: duplicate-action
tests: IAW-0001
added_by: Rudraksh Sharma
---
# A LangGraph agent step places one order twice

## What happened

A short reproduction: an agent tool sends an order to a service. With the default retry setting, one request can
place two orders. The report shows two orders for one request ("orders committed: 2"). It is a reproduction the
reporter built on langgraph 1.2.20, with the first reply dropped on purpose, not a report of an incident in
production.

## Why it broke

The service saved the order, then the reply was lost. The retry could not tell "it failed" from "it worked and the
answer got lost". People in the thread suggest retrying only when the connection was never made, and giving each
action an id the service can recognise. These are suggestions from users, not an official fix. The issue was open
when we read it on 16 December 2026.

## The test

[IAW-0001](../situations/agents/duplicate-action/lost-reply-double-action.toml): the change goes through, the reply is
lost, and the agent makes it again.

## Sources

- Public issue by astrogilda, 7 November 2026: https://github.com/langchain-ai/langgraph/issues/9622
