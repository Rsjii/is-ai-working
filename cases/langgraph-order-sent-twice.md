---
title: LangGraph, one order placed twice
company: Reproduced in LangGraph
built: An agent step that places an order
part: agents
status: not stated
verdict: Partly
stuck_at: repeated actions
evidence: public bug report
date: 2026-11-07
source: https://github.com/langchain-ai/langgraph/issues/9622
added_by: Rudraksh Sharma
---
# LangGraph, one order placed twice

## What was built

A short reproduction: an agent tool sends an order to a service.

## Is it working?

**Partly.** The order goes through, but with the default retry setting it can go through twice. The report shows two orders for one request.

## Where it got stuck

The service saved the order, then the reply was lost. The retry could not tell "it failed" from "it worked and the answer got lost".

## What fixed it

People in the thread suggest retrying only when the connection was never made, and giving each action an ID the service can recognise. These are suggestions from users, not an official fix.

## Still open

The issue was open when we read it on 16 December 2026.

## Sources

- Public issue by astrogilda, 7 November 2026: https://github.com/langchain-ai/langgraph/issues/9622
