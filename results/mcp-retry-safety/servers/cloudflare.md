# Cloudflare: what happens when an agent sends the same change twice

Code read: [cloudflare/mcp-server-cloudflare](https://github.com/cloudflare/mcp-server-cloudflare) at commit `a21972e219` (2026-10-22). We read the code. We did not run it.

Scope: All servers under apps/ and shared tools in packages/mcp-common (162 tool registration sites). 20 change something: workers-bindings (10), browser-rendering (3), radar URL scanner (1), dex-analysis (2), sandbox-container (4). Left out as read-only: other tools, including POST queries (GraphQL analytics, observability, search) and page-render get_url_* tools. The workers-bindings server calls itself deprecated in favour of the Cloudflare API MCP server. That newer server has public code at https://github.com/cloudflare/mcp (1306 stars); NOT audited here. Cloudflare SDK read at v4.2.0.

## The situation

The first call succeeded, the reply was lost, and the agent sends the same call again with the same input.

| Result of the second call | Tools |
|---|---|
| Refused | 8 |
| Stays one | 5 |
| Done twice | 3 |
| Depends on the input | 2 |
| Unknown | 2 |

## The server itself

- Sends a request again by itself: Yes, writes too, in tools that use its SDK. Tools that use the official 'cloudflare' SDK 4.2.0 (KV, R2, D1, Hyperdrive, browser crawl/session) keep its default maxRetries=2 (up to 3 sends) for every method, on connection errors, timeouts, 408, 409, 429 and 5xx. No idempotency header is configured. So one d1_database_query INSERT or start_crawl can run up to 3 times, and a create whose first try succeeded can be answered with 'already exists'. URL scan, DEX capture and sandbox tools use plain fetch or Durable Object calls with no retry.
- Timeout: 60 s per SDK attempt; none set for plain fetch. SDK default 60 s, retried. cloudflareFetch sets no timeout. Sandbox exec: 2 min default, 10 min max.
- Idempotency key: none. No tool accepts a key; the SDK sends one only if a subclass sets idempotencyHeader, and no key is passed by the server.

## Every tool that changes something

| Tool | Second call | Why | Hints | Look first with | Proof |
|---|---|---|---|---|---|
| `browser-rendering/start_crawl` | Done twice | Each POST starts a job and returns a new job id; a second crawl runs and the first job id is unknown to the agent. | not set | - | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/browser-rendering/src/tools/browser.tools.ts#L458) |
| `dex-analysis/dex_create_remote_pcap` | Done twice | Plain POST of a new device command with no key, so a second command is queued. Not confirmed in the vendor's docs. | not set | dex-analysis/dex_list_remote_captures | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/dex-analysis/src/tools/dex-analysis.tools.ts#L237) |
| `dex-analysis/dex_create_remote_warp_diag` | Done twice | Plain POST of a new device command with no key, so a second command is queued. Not confirmed in the vendor's docs. | not set | dex-analysis/dex_list_remote_captures | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/dex-analysis/src/tools/dex-analysis.tools.ts#L283) |
| `workers-bindings/kv_namespace_update` | Stays one | Setting the same title on the same id leaves the same state. | contradicts the code | workers-bindings/kv_namespace_get | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/workers-bindings/src/tools/kv_namespace.tools.ts#L238) |
| `workers-bindings/hyperdrive_config_edit` | Stays one | A PATCH with the same values leaves the same config. | contradicts the code | workers-bindings/hyperdrive_config_get | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/workers-bindings/src/tools/hyperdrive.tools.ts#L252) |
| `sandbox-container/container_initialize` | Stays one | It always kills then creates, so a repeat ends in one fresh container. Anything done in the container between the two calls is lost. | not set | sandbox-container/container_ping | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/sandbox-container/server/container-tools.ts#L47) |
| `sandbox-container/container_file_delete` | Stays one | The path is already gone; rm fails and the reply is 'File deleted: false.', not flagged as an error. | not set | sandbox-container/container_files_list | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/sandbox-container/server/container-tools.ts#L80) |
| `sandbox-container/container_file_write` | Stays one | Same content is written over the same path. | not set | sandbox-container/container_file_read | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/sandbox-container/server/container-tools.ts#L96) |
| `workers-bindings/kv_namespace_create` | Refused | The API returns 400 if the account already owns a namespace with that title. | safer than needed | workers-bindings/kv_namespaces_list | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/workers-bindings/src/tools/kv_namespace.tools.ts#L102) |
| `workers-bindings/kv_namespace_delete` | Refused | Delete by id; on the second call the namespace no longer exists. | safer than needed | workers-bindings/kv_namespaces_list | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/workers-bindings/src/tools/kv_namespace.tools.ts#L145) |
| `workers-bindings/r2_bucket_create` | Refused | Bucket names are unique per account: 409 BucketConflict (10073). The SDK retries 409 too. | safer than needed | workers-bindings/r2_bucket_get | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/workers-bindings/src/tools/r2_bucket.tools.ts#L87) |
| `workers-bindings/r2_bucket_delete` | Refused | The bucket no longer exists (NoSuchBucket). | safer than needed | workers-bindings/r2_buckets_list | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/workers-bindings/src/tools/r2_bucket.tools.ts#L165) |
| `workers-bindings/d1_database_create` | Refused | The API refuses an existing name (code 7502), shown by Cloudflare's own wrangler source. | safer than needed | workers-bindings/d1_databases_list | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/workers-bindings/src/tools/d1.tools.ts#L85) |
| `workers-bindings/d1_database_delete` | Refused | Delete by id; the database is already gone. | safer than needed | workers-bindings/d1_databases_list | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/workers-bindings/src/tools/d1.tools.ts#L128) |
| `workers-bindings/hyperdrive_config_delete` | Refused | Delete by id; the config is already gone. | safer than needed | workers-bindings/hyperdrive_configs_list | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/workers-bindings/src/tools/hyperdrive.tools.ts#L112) |
| `radar/create_url_scan` | Refused | The API reference lists 409 'hostname was recently scanned' for a repeat submission. | not set | - | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/radar/src/tools/url-scanner.tools.ts#L95) |
| `workers-bindings/d1_database_query` | Depends on the input | SQL is passed through. SELECT: one. INSERT without a unique key or UPDATE x = x + 1: two. DDL such as CREATE TABLE without IF NOT EXISTS: error. UPDATE to fixed values or DELETE: one. | contradicts the code | workers-bindings/d1_database_query (SELECT) | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/workers-bindings/src/tools/d1.tools.ts#L212) |
| `sandbox-container/container_exec` | Depends on the input | The command string goes to sh -c. Read-only commands: one. Appends (>>), package installs, network POSTs: two. Idempotent commands: one. | not set | sandbox-container/container_file_read | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/sandbox-container/server/container-tools.ts#L68) |
| `browser-rendering/cancel_crawl` | Unknown | A cancelled job has no more to cancel, but neither code nor docs opened say whether the second DELETE succeeds or errors. | not set | browser-rendering/get_crawl_result | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/browser-rendering/src/tools/browser.tools.ts#L544) |
| `browser-rendering/kill_browser_session` | Unknown | The session is gone after the first call; the reply to a second DELETE is not documented in anything opened. | not set | browser-rendering/list_browser_sessions | [code](https://github.com/cloudflare/mcp-server-cloudflare/blob/a21972e219289337731a066befb5c66886b9ce7b/apps/browser-rendering/src/tools/browser.tools.ts#L622) |

## A fix

- Set maxRetries to 0 on the SDK client for POST requests, or allow retries only for reads.
- Set the three hints on the tools that have none. Issues #521 and #544 already ask for this.

## Already reported by others

- [Tools are missing ToolAnnotations, and no tool sets openWorldHint](https://github.com/cloudflare/mcp-server-cloudflare/issues/521) by katayama8000 (open): Already reports the missing hints.
- [fix(sandbox-container): missing MCP ToolAnnotations on destructive container tools](https://github.com/cloudflare/mcp-server-cloudflare/issues/544) by mmalinovski (open): Already reports missing hints on the sandbox tools.

## What we are not certain of

- SDK resend is read from library source, not observed.
- Second-delete replies for KV, D1 and Hyperdrive are assumed not-found from API semantics; no docs page opened states it.
- Whether the URL Scanner or DEX API deduplicates a repeat submission is not documented in pages opened.
- D1 duplicate-name refusal comes from wrangler source (error 7502), not a docs page.

Is something wrong here? The proof links point to the exact lines, and we will correct it.
