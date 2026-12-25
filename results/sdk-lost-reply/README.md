# The write may have gone through. 1 of 10 agent SDKs says so

An agent calls a tool to make a change, and the reply is late or lost. We read the source of 10 agent SDKs to see what the agent
is told by default. **Read, not run.** We ran seven other SDKs in [7 agent SDKs and a slow reply](../sdk-slow-reply/).

| SDK | Version | Default time limit (local server) | Sends the call again by itself | What the agent is told |
|---|---|---|---|---|
| Haystack | 3.1.1 | 30 s | **Yes**, after a dropped HTTP connection: up to 4 sends in all, for any tool | an error |
| Google ADK | 2.17.1 | 5 s, 300 s over HTTP | Once, only if the server says the session has ended | an error |
| AutoGen | 0.7.5 | 5 s, 300 s over HTTP | No | an error |
| Agno | 3.3.6 | 10 s | No | an error |
| LlamaIndex | 0.7.0 | 30 s | No | an error |
| Claude Agent SDK | 0.2.205 / 0.3.358 | 60 s over HTTP | Documented for tools marked read-only or idempotent | an error (from a user report) |
| Semantic Kernel | 1.48.0 | none | No | nothing, it waits |
| smolagents | 1.26.2 | none | No | nothing, it waits; a code agent stops counting after 30 s |
| DSPy | 3.5.1 | none | No | nothing, it waits |
| Mastra | 2.13.2 | 60 s | Only tools marked read-only or idempotent, or calls that were never sent | **"The tool may have run on the server, so it was not called again."** (dropped connection) |

## What it means

"Timed out" sounds like "it failed", so an agent tries again. "It may have run" tells it to look first. If you build on an SDK,
read the exact text your agent gets after a timeout, and choose the time limit yourself.

## Method and limits

- Two readers read every SDK without seeing each other's answers. Three differed on one point, which was settled in the code or the
  documentation. The readers were AI agents, and a script checked every quoted line.
- The program behind the Claude Agent SDK is closed. Its row comes from the documentation and from
  [a user report](https://github.com/anthropics/claude-agent-sdk-typescript/issues/565).
- AutoGen was read with version 1.30.0 of the MCP library. A fresh install can pull version 2, which it does not support yet.
- Credit: mac146 reported the Haystack resend and wrote
  [the open fix](https://github.com/deepset-ai/haystack-core-integrations/pull/4415). arthurfiorette wrote
  [the change](https://github.com/mastra-ai/mastra/pull/29492) that stopped Mastra from sending such a call again.

Data, with the line of code for each answer: [sdks.csv](sdks.csv).
