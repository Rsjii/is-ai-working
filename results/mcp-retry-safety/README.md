# What happens when an AI agent sends the same change twice?

15 official MCP servers, 626 tools that change something, one question: the change went through, the reply was lost, and the
agent asks again. **We read the code of all 15 and ran two of them, [Redis and MongoDB](../redis-duplicate-writes/).**

## The answer

An agent asks a tool to make a change. The change goes through, the reply is lost, and the agent asks again. We read the official
MCP servers of 15 well-known products to see what happens next.

1. **Only 1 of 626 tools that change something lets the agent mark the second request as a retry.** It is `call_aws`, which passes on AWS's own
   client token. No other tool accepts an idempotency key.
2. **129 tools make the change a second time.** 100 refuse the second request, 259 end in the same state, 104 depend on the input, and 34 could
   not be settled from public code and documentation.
3. **What stops a duplicate is usually a unique name or id.** A project with a taken name is refused. An issue, a comment, an incident or a
   queue entry has no such name, so a second one is made.
4. **10 of 626 tools tell the agent that the outcome is not known.** The others return a general error, or nothing at all.
5. **Some servers send a write again by themselves.** The client libraries inside the Redis and Cloudflare servers repeat a request after a timeout,
   writes included, and the servers do not turn this off.

## Servers

| Server | Tools that change something | Done twice | Refused | Stays one | Depends on input | Unknown | Hints that contradict the code |
|---|---|---|---|---|---|---|---|
| [Azure](servers/azure.md) | 215 | 32 | 18 | 113 | 31 | 21 | 12 |
| [GitHub](servers/github.md) | 85 | 10 | 18 | 41 | 12 | 4 | 14 |
| [Playwright](servers/playwright.md) | 54 | 17 | 7 | 25 | 5 | 0 | 15 |
| [Chrome DevTools](servers/chrome-devtools.md) | 46 | 10 | 7 | 21 | 7 | 1 | 3 |
| [Grafana](servers/grafana.md) | 37 | 9 | 6 | 3 | 18 | 1 | 3 |
| [Sentry](servers/sentry.md) | 33 | 10 | 6 | 15 | 2 | 0 | 0 |
| [Redis](servers/redis.md) | 30 | 9 | 4 | 14 | 3 | 0 | 1 |
| [MongoDB](servers/mongodb.md) | 29 | 6 | 7 | 6 | 10 | 0 | 7 |
| [Terraform](servers/terraform.md) | 24 | 2 | 14 | 6 | 2 | 0 | 3 |
| [Cloudflare](servers/cloudflare.md) | 20 | 3 | 8 | 5 | 2 | 2 | 3 |
| [Supabase](servers/supabase.md) | 18 | 7 | 1 | 4 | 3 | 3 | 0 |
| [Stripe (last public version)](servers/stripe.md) | 12 | 7 | 1 | 0 | 3 | 1 | 2 |
| [Notion](servers/notion.md) | 10 | 4 | 0 | 3 | 2 | 1 | 0 |
| [AWS Serverless](servers/aws-serverless.md) | 7 | 3 | 2 | 2 | 0 | 0 | 0 |
| [AWS EKS](servers/aws-eks.md) | 5 | 0 | 1 | 1 | 3 | 0 | 0 |
| [AWS API](servers/aws-api.md) | 1 | 0 | 0 | 0 | 1 | 0 | 0 |
| [Elasticsearch](servers/elastic.md) | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **Total** | **626** | **129** | **100** | **259** | **104** | **34** | **63** |

Elasticsearch's server only reads. Playwright and Chrome DevTools act on a browser page: a second click is counted as a second click, whatever
the page does with it. AWS is a collection; we read its most downloaded server and two more that change something.

### Marked as safe to repeat, but not safe

`idempotentHint: true` tells a client that a repeat has no further effect. Some agent SDKs use it to decide whether to send a call again.

| Server | Tool | What a repeat does | Proof |
|---|---|---|---|
| Azure | `azurebackup_container_refresh` | Each call POSTs a new container discovery run; nothing in the server stops a second one. | [code](https://github.com/microsoft/mcp/blob/b6007b0fd9948cc763cbba48a8077ad660645d7c/tools/Azure.Mcp.Tools.AzureBackup/src/Services/RsvBackupOperations.cs#L2832) |
| Azure | `azurebackup_protectableitem_inquire` | Each call POSTs a new inquiry run. While the first still runs a 409 is reported as accepted; after it ends a second run starts. | [code](https://github.com/microsoft/mcp/blob/b6007b0fd9948cc763cbba48a8077ad660645d7c/tools/Azure.Mcp.Tools.AzureBackup/src/Services/RsvBackupOperations.cs#L275) |
| Azure | `servicefabric_managedcluster_nodetype_restart` | A second POST restart restarts the nodes again. | [code](https://github.com/microsoft/mcp/blob/b6007b0fd9948cc763cbba48a8077ad660645d7c/tools/Azure.Mcp.Tools.ServiceFabric/src/Services/ServiceFabricService.cs#L150) |
| Azure | `azuremigrate_platformlandingzone_request` | check/status: read (stays one); update: same parameters (stays one); createmigrateproject: PUT by name (stays one); download: same file again (stays one); generate: a second POST starts a second generation (done twice). | [code](https://github.com/microsoft/mcp/blob/b6007b0fd9948cc763cbba48a8077ad660645d7c/tools/Azure.Mcp.Tools.AzureMigrate/src/Services/PlatformLandingZoneService.cs#L115) |
| Azure | `compute_vm_power-state` | start, stop, deallocate: same state (stays one). restart: the VM restarts a second time (done twice). | [code](https://github.com/microsoft/mcp/blob/b6007b0fd9948cc763cbba48a8077ad660645d7c/tools/Azure.Mcp.Tools.Compute/src/Services/ComputeService.cs#L1176) |
| Grafana | `query_datasource` | Read queries change nothing. A writing query (SQL INSERT, Flux to()) runs again, if credentials allow. | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/query_datasource.go#L873) |
| Grafana | `render_grafana_app` | Same as query_datasource: reads change nothing, writing queries run twice. | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/app.go#L177) |
| Redis | `json_del` | Root '$' or a plain object member: stays one (nothing left to delete). A positional array path such as '$.items[0]' or '$.items[-1]' matches the next element on the second call, so two elements are removed. | [code](https://github.com/redis/mcp-redis/blob/4171db8ba6675c46ad1a7e9a3d1674b0fdf68e95/src/tools/json.py#L90) |

### What good looks like

- **Terraform:** after a dropped connection or a 502, 503 or 504, its client resends reads and deletes, but not creates and updates.
- **Grafana:** when an incident was created and a later step fails, the error says "incident was created, do not retry".
- **Sentry:** `create_metric_monitor` says that creation may have partially succeeded.
- **AWS:** `call_aws` lets the agent pass `--client-token` on operations that support it.

## The data

- [tools.csv](tools.csv): one row per tool, with the link to the line of code, the quote and the hints.
- [servers.json](servers.json): one entry per server, with its retries, time limits, fixes and what others reported.
- [servers/](servers/): one page per server.

This is an audit, not a ranking. A server with more tools has more of everything, and a second click is not a second invoice.

## Method and limits

- Every tool was read by two readers who did not see each other's answers. They disagreed on 85 of 626 tools. A third reader opened the code and the
  vendor's documentation for each; 45 first answers changed. All readers were AI agents (Claude). A script checked that every quoted line stands in the code at
  the named commit.
- **Reading code is not running it.** Only Redis and MongoDB were run. For the others, a vendor's API can refuse a duplicate in a way that neither the server's code nor the documentation shows. For 22 of the
  tools counted as "done twice" outside Azure and the browser servers, we found no vendor page that says so in words; the page of each server says which.
- For Azure, 24 free-text tools of one service count as "depends on the input". Counting each as a second message would move them to "done twice".
- The hints were read by two readers, not three.
- Stripe's current server is not public. We read the last public version that ran the tools itself (February 2026).
- Several of these points were reported before us, among others by 1SS28 (GitHub, issue #3973) and aurumflux20 (MongoDB, issue #1432). Each vendor page links them.


Is something wrong here? The links point to the exact lines. Open an issue and we will correct it in public.
