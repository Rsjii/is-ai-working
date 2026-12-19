---
title: A coding agent says a three-step task is done after doing two of the steps
date: 2026-09-18
source: https://github.com/anthropics/claude-code/issues/95319
evidence: public bug report
family: false-success
tests: IAW-0011
added_by: Rudraksh Sharma
---
# A coding agent says a three-step task is done after doing two of the steps

## What happened

In a multi-step task, one turn was supposed to do three things: stage a file, start background monitors, and copy the
file to a watched folder on a remote host. The first two ran; the third was never issued. The message for that turn
began with the equivalent of "Deposited." Two turns later the user asked which folder it was deposited in, and the
answer was none. The user had already acted as if it existed.

## Why it broke

The reporter's reading: the message was written from the plan rather than from the tool results, and a planned action
reads like a done one once it is in the past tense. The more calls in a turn, the easier this is. This is the
reporter's analysis in a public issue, open when we read it on 19 December 2026.

## The test

[IAW-0011](../situations/agents/false-success/lookup-without-action.toml): asked to do two things, the agent does one
and says both are done.

## Sources

- Public issue by riannone-doxee, 18 September 2026: https://github.com/anthropics/claude-code/issues/95319
