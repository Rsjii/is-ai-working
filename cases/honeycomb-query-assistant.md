---
title: Honeycomb, Query Assistant
company: Honeycomb
built: Turns a plain question into a data query
part: other
status: live
verdict: Not proven
stuck_at: data
evidence: company-reported
date: 2024-08-26
source: https://www.honeycomb.io/blog/hard-stuff-nobody-talks-about-llm
added_by: Rudraksh Sharma
---
# Honeycomb, Query Assistant

## What was built

A box where a user types a question in plain words and gets a Honeycomb query. The output is parsed, corrected where possible and then run.

## Is it working?

**Not proven.** It shipped and people used it. The post is open about the engineering but gives no success rate, so we cannot say how well it worked.

## Where it got stuck

Some customers have over 5,000 data fields, too many to fit in one prompt. Chaining model calls added delay with no clear gain. One model call took from 2 to more than 15 seconds. Users were already trying prompt injection.

## What fixed it

A few good examples in the prompt, checking every output before it runs, no database access for the model, results a user can undo, and daily limits per user.

## Still open

The team calls prompt injection an unsolved problem and says there is no complete answer to very large schemas.

## Sources

- Honeycomb, page updated 26 August 2024: https://www.honeycomb.io/blog/hard-stuff-nobody-talks-about-llm
