# Elasticsearch: what happens when an agent sends the same change twice

Code read: [elastic/mcp-server-elasticsearch](https://github.com/elastic/mcp-server-elasticsearch) at commit `bda3a9a9ad` (2026-12-10). We read the code. We did not run it.

Scope: All 5 registered tools read: list_indices, get_mappings, search, esql, get_shards. None changes anything: search sends the Search API with the query body, esql sends the ES|QL query API (a read-only query language), the other three are reads. Custom tools (esql / search_template) exist in the config types but no code registers them (open issue 264). So 0 tools to judge. README calls the server deprecated in favour of the Agent Builder MCP endpoint; its code is public in elastic/kibana (x-pack/platform/plugins/shared/agent_builder, seen via gh api), not audited here.

## The situation

The first call succeeded, the reply was lost, and the agent sends the same call again with the same input.

| Result of the second call | Tools |
|---|---|

## The server itself

- Sends a request again by itself: No. No write tools exist and the server configures no retry. The elasticsearch-rs library's own behaviour was not checked and does not matter for writes here.
- Timeout: none set. The transport is built without a timeout.
- Idempotency key: none. No write tools.

## Every tool that changes something

| Tool | Second call | Why | Hints | Look first with | Proof |
|---|---|---|---|---|---|

## A fix

- Nothing to fix here: every tool only reads.

## Already reported by others

- [tools.include / tools.exclude / tools.custom are not wired into ToolRouter execution lifecycle in Elasticsearch MCP server](https://github.com/elastic/mcp-server-elasticsearch/issues/264) by 0xrehan (open): Custom tools are not exposed.
- [add new tool for all API access](https://github.com/elastic/mcp-server-elasticsearch/pull/57) by TocharianOU (closed): A proposed arbitrary-API tool, not merged.

## What we are not certain of

- A search body is free input, but the _search endpoint cannot write; this is Elasticsearch API semantics, no docs page was opened.
- Successor in kibana not audited.

Is something wrong here? The proof links point to the exact lines, and we will correct it.
