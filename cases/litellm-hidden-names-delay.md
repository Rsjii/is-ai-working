---
title: LiteLLM, hiding personal data slowed replies
company: A team using LiteLLM
built: Hides personal data before text reaches the model
part: other
status: live
verdict: Partly
stuck_at: speed
evidence: public bug report
date: 2026-12-15
source: https://github.com/BerriAI/litellm/issues/58782
added_by: Rudraksh Sharma
---
# LiteLLM, hiding personal data slowed replies

## What was built

A gateway that replaces names with placeholders before the text reaches the model, then puts the names back in the reply.

## Is it working?

**Partly.** The names are protected, but the reply no longer streams. In the reporter's deployment the first words arrived after about 11 seconds, not 0.3.

## Where it got stuck

To put the names back, the gateway collected the whole reply before sending any of it.

## What fixed it

Nothing yet. The report includes a script that reproduces the delay.

## Still open

The issue was open when we read it on 16 December 2026.

## Sources

- Public issue by dbashkirov, 15 December 2026: https://github.com/BerriAI/litellm/issues/58782
