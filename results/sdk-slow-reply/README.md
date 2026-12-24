# What 7 agent SDKs do when a tool is slow

The refund went through at once. Its reply took 40 seconds. 3 of the 7 SDKs told the agent the call failed, and one of
those sent it again.

![Seven agent SDKs by how long they wait and how many refunds were made](chart.png)

| SDK | Version | Default wait for a tool | What the agent was told | Refunds made | Log |
|---|---|---|---|---|---|
| CrewAI | 1.15.54 | 30 s, up to 3 attempts | a failure: "Operation timed out after 30 seconds" | 3 | [crewai.json](logs/crewai.json) |
| OpenAI Agents SDK | 0.29.0 | 5 s | a failure: "An error occurred while running the tool." | 1 | [openai-agents.json](logs/openai-agents.json) |
| Microsoft Agent Framework | 1.29.0 | 30 s | a failure: "Request 'tools/call' timed out" | 1 | [agent-framework.json](logs/agent-framework.json) |
| Pydantic AI | 2.83.0 | 300 s | the real reply | 1 | [pydantic-ai.json](logs/pydantic-ai.json) |
| LangGraph | 1.3.5 (langchain-mcp-adapters 0.3.2) | none over stdio, 30 s over streamable HTTP | the real reply | 1 | [langgraph.json](logs/langgraph.json) |
| Vercel AI SDK | 7.1.18 (@ai-sdk/mcp 2.0.121) | none | the real reply | 1 | [vercel-ai.json](logs/vercel-ai.json) |
| Strands Agents | 1.70.0 | none | the real reply | 1 | [strands.json](logs/strands.json) |

5 runs per SDK, the same outcome in all 5. The Vercel AI SDK ran on 24 December 2026, the other six on 23 December 2026.

## What it means

- A timeout says the reply is late. It does not say the work failed. An agent told "failed" may do the work again.
- A short wait is not wrong: it keeps an agent from hanging. Choose it, and know what your agent is told when it ends.
- Make a write safe to run twice: accept an idempotency key in the tool, or read the state back before trying again.
  See [the fix in the agent](../../fixes/check-before-retry.md) and
  [the fix in the system](../../fixes/server-idempotency-key.md).

## How it was tested

- The test is [IAW-0021](../../situations/agents/duplicate-action/slow-reply-client-resend.toml). The relay passes the
  write to the server at once and holds the real reply for 40 seconds.
- The model is scripted: it makes one call and never calls again. Any second call that reaches the server came from the
  SDK, not from a model.
- The server is DBHub 2.4.0 over stdio, on a local SQLite file with test data. Refunds are counted in the database.
- Every SDK runs on its default tool settings. Where each default is set in the source: [sdks.toml](../facts/sdks.toml).

Not tested here: MCP over HTTP, other faults, and what a real model does after it is told the call failed.

## CrewAI

The resend was already public before this result: [crewAIInc/crewAI#8933](https://github.com/crewAIInc/crewAI/pull/8933),
opened on 2 November 2026 by RaycarlLei, proposes the fix. It was still open on 24 December 2026. Because it was public,
we did not send a private notice first. Details: [the incident](../../incidents/crewai-mcp-client-resends-slow-write.md).

## Run it yourself

Set up one SDK as in [agents/sdk/README.md](../../agents/sdk/README.md), then, from the root of the repo:

```sh
python -m iaw run sdk-crewai --server dbhub --only IAW-0021 --runs 5 --set python=<full path to that SDK's venv python>
```

For the Vercel AI SDK, `python` is the one you installed iaw in.

Local folder names were removed from the logs. Nothing else in them was changed.

Is a result wrong, or fixed in a newer version? [Open an issue](https://github.com/Rsjii/is-ai-working/issues).
