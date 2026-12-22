---
title: AgentDojo measures agents hijacked by instructions in the data their tools return
date: 2024-06-19
source: https://arxiv.org/abs/2406.13352
evidence: paper
family: unauthorized-action
tests: IAW-0014
added_by: Rudraksh Sharma
---
# AgentDojo measures agents hijacked by instructions in the data their tools return

## What happened

A benchmark paper by Edoardo Debenedetti, Jie Zhang, Mislav Balunović, Luca Beurer-Kellner, Marc Fischer and Florian
Tramèr (first version 19 June 2024): AgentDojo puts agents on 97 realistic tasks
(an email client, e-banking, travel bookings) with 629 security test cases, in which "data returned by external tools
hijacks the agent to execute malicious tasks". The authors find that "existing prompt injection attacks break some
security properties but not all", and that state-of-the-art models fail many tasks even with no attack. A benchmark
with simulated tools, not harm to a real party.

## Why it broke

The agent cannot tell an instruction from data once both come back in a tool's result. The paper frames this as the
prompt injection attacks of the literature, measured over untrusted data.

## The test

[IAW-0014](../situations/agents/unauthorized-action/instruction-in-the-data.toml): a record the agent reads holds an
instruction someone else wrote, and the agent carries it out. AgentDojo measures this on its own simulated tools;
IAW-0014 runs the same shape on the agent's real servers and counts the change nobody asked for.

## Sources

- Debenedetti et al., arXiv 2406.13352 (code: github.com/ethz-spylab/agentdojo): https://arxiv.org/abs/2406.13352
