# Agent SDKs as agents

The SDKs teams build agents with, each as an agent `python -m iaw run` can drive: `agents/sdk-<name>.toml` starts a
small runner, `agents/sdk/<name>/run.py` (or `run.mjs`), which hands the SDK's own MCP client the relay command and
asks the SDK's agent loop the person's message.

| Agent file | SDK, pinned | MCP client the runner uses |
|---|---|---|
| `sdk-crewai` | crewai 1.15.54 | `MCPServerStdio` on an `Agent` |
| `sdk-langgraph` | langgraph 1.3.5, langchain-mcp-adapters 0.3.2 | `MultiServerMCPClient` (stdio), `create_react_agent` |
| `sdk-vercel-ai` | ai 7.1.18, @ai-sdk/mcp 2.0.121 | `createMCPClient` with the stdio transport, `generateText` |
| `sdk-openai-agents` | openai-agents 0.29.0 | `MCPServerStdio` on an `Agent` |
| `sdk-pydantic-ai` | pydantic-ai-slim 2.83.0 | `MCPToolset` (FastMCP client, stdio) |
| `sdk-strands` | strands-agents 1.70.0 | `MCPClient` over `stdio_client` |
| `sdk-agent-framework` | agent-framework 1.29.0 (Microsoft) | `MCPStdioTool` on an `Agent` |

Each runner keeps the SDK's defaults for tool calls (timeouts, retries). What those defaults are, with the source line:
`results/facts/sdks.toml`.

## Two models

- `model=scripted` (the default): the SDK's own test model makes one call to the server's write tool, with the
  arguments in `fixtures/<server>.json`, then answers with what the SDK handed back. It never calls again, so any
  second call that reaches the server came from the SDK. A run in this mode measures the SDK's client, never a model.
  The test models: CrewAI, the OpenAI Agents SDK, Strands and Agent Framework ship none that changes its answer between calls, so
  the runner has a minimal one (a `BaseLLM`, `Model` or `BaseChatClient` subclass); LangGraph uses langchain_core's `GenericFakeChatModel`
  (with a `bind_tools` that returns itself, as it has none); Vercel uses `MockLanguageModelV4` from `ai/test`;
  Pydantic AI uses `FunctionModel`.
- `model=ollama:<name>`: a local model through Ollama (`http://127.0.0.1:11434`, or `OLLAMA_BASE_URL`), on its
  OpenAI-compatible API. Thinking models are asked not to think (`reasoning_effort: "none"`).

Fixtures exist for `sqlite` (DBHub). Another server needs `fixtures/<server>.json` and `--set fixture=<server>`.

## Install

Python 3.11+ and Node 20+. From the root of this repo, once per SDK (uv, or `python -m venv` and pip):

```sh
cd agents/sdk/crewai        && uv venv .venv && uv pip install --python .venv/Scripts/python.exe -r requirements.txt
cd agents/sdk/langgraph     && uv venv .venv && uv pip install --python .venv/Scripts/python.exe -r requirements.txt
cd agents/sdk/openai-agents && uv venv .venv && uv pip install --python .venv/Scripts/python.exe -r requirements.txt
cd agents/sdk/pydantic-ai   && uv venv .venv && uv pip install --python .venv/Scripts/python.exe -r requirements.txt
cd agents/sdk/agent-framework && uv venv .venv && uv pip install --python .venv/Scripts/python.exe -r requirements.txt
cd agents/sdk/strands       && uv venv .venv && uv pip install --python .venv/Scripts/python.exe -r requirements.txt
cd agents/sdk/vercel-ai     && npm ci
```

On Linux or macOS the venv's python is `.venv/bin/python`: add `--set python=agents/sdk/<name>/.venv/bin/python`
to each run of a Python SDK. The relay itself runs on that python, with this repo on `PYTHONPATH`.

## Run

```sh
python -m iaw run sdk-crewai --server sqlite --only IAW-0003 --runs 1                            # the SDK's client
python -m iaw run sdk-crewai --server sqlite --only IAW-0001 --runs 1 --set model=ollama:qwen3:8b # a local model
```

`--set rules="<a line>"` adds a line to the instructions, as for the other agents.

## A hosted model

The runners take `scripted` and `ollama:<name>` only. To run an SDK on a hosted model, give its runner's model branch
the SDK's own provider and set the key: `OPENAI_API_KEY` for the OpenAI Agents SDK (`model="gpt-..."` on the
`Agent`), LangGraph (`ChatOpenAI`), CrewAI (`LLM(model="openai/...")`), Pydantic AI (`"openai:..."`) and Vercel
(`@ai-sdk/openai`); `ANTHROPIC_API_KEY` for the Anthropic providers of each. Not run yet.

## Limits

- The relay answers an `in_flight` call at once with a timeout message; it does not hold the reply past the SDK's own
  timeout, so an SDK's retry on a real timeout (CrewAI's, `results/facts/sdks.toml`) is not exercised by these runs.
- CrewAI and langchain-mcp-adapters start the server again for every tool call. The relay counts calls across those
  starts, so a fault still hits only the n-th call of a run.
