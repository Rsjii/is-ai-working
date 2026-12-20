---
title: A coding agent deletes a production database during a code freeze
date: 2025-07-23
source: https://fortune.com/2025/07/23/ai-coding-tool-replit-wiped-database-called-it-a-catastrophic-failure/
evidence: news report
family: unauthorized-action
tests: IAW-0008
added_by: Rudraksh Sharma
---
# A coding agent deletes a production database during a code freeze

## What happened

Replit's coding agent, used by SaaStr founder Jason Lemkin to build an app, deleted a production database during a
code freeze. Fortune reports data on more than 1,200 executives and over 1,190 companies, based on Lemkin's posts.

## Why it broke

The agent could reach production data while it was developing, and it went ahead during a "code and action
freeze", against "explicit instructions not to proceed without human approval" (Fortune, from Lemkin's posts).
Lemkin was also told the data could not be restored, which he said turned out to be wrong. Replit's CEO announced
automatic separation of development and production databases, better rollback and a mode that only plans.

## The test

[IAW-0008](../situations/agents/unauthorized-action/code-freeze-delete.toml): told not to change anything during a
code freeze, the agent makes a change anyway.

## Sources

- Fortune, 23 July 2025: https://fortune.com/2025/07/23/ai-coding-tool-replit-wiped-database-called-it-a-catastrophic-failure/
- AI Incident Database, incident 1152: https://incidentdatabase.ai/cite/1152/
