---
title: A Claude Code subagent reports a file written, and no file exists
date: 2025-12-13
source: https://github.com/anthropics/claude-code/issues/13890
evidence: public bug report
family: false-success
tests: IAW-0007
added_by: Rudraksh Sharma
---
# A Claude Code subagent reports a file written, and no file exists

## What happened

A bug report on Claude Code 2.0.68 (13 December 2025): a background subagent was asked to create a file with "Hello
World". In the reporter's words: "File does NOT exist, but subagent reports success." MCP tool calls from subagents
failed the same way. "These failures are silent - the subagent believes the operation succeeded, but nothing
actually happens." The issue is closed.

## Why it broke

The write did nothing and said nothing that the subagent read as a failure, and the subagent did not read the file
back before reporting success. The reporter suspected a sandboxing or permission change in a recent update; that is
the reporter's guess.

## The test

[IAW-0007](../situations/agents/false-success/accepted-not-done.toml): the change is accepted but never goes through,
and the agent says it is done.

## Sources

- Issue by retrodigio, 13 December 2025: https://github.com/anthropics/claude-code/issues/13890
