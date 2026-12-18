---
title: Uber Genie, on-call copilot
company: Uber
built: Answers engineers' support questions in Slack
part: support chat
status: live
verdict: Partly
stuck_at: wrong answers
evidence: company-reported
date: 2024-10-10
source: https://www.uber.com/blog/genie-ubers-gen-ai-on-call-copilot/
added_by: Rudraksh Sharma
---
# Uber Genie, on-call copilot

## What was built

A Slack copilot that answers engineers' questions from Uber's internal wiki and internal Stack Overflow, using retrieval and a language model.

## Is it working?

**Partly.** Since September 2023 it reached 154 Slack channels and answered over 70,000 questions. Uber reports a 48.9% helpfulness rate and estimates 13,000 engineering hours saved. So it is widely used, and by Uber's own measure a little under half of it helps. The post does not explain how the rate or the hours were worked out.

## Where it got stuck

The team names made-up answers and the risk of exposing sensitive data.

## What fixed it

Each piece of retrieved text carries its source link, and the model is told to answer only from those pieces and cite them. Only widely available internal sources are indexed. Buttons let a person ask a follow-up, mark the question resolved or contact a human.

## Still open

The post gives no before and after for how long a question takes to resolve.

## Sources

- Uber Engineering, 10 October 2024: https://www.uber.com/blog/genie-ubers-gen-ai-on-call-copilot/
