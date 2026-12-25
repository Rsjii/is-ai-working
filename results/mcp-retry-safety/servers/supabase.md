# Supabase: what happens when an agent sends the same change twice

Code read: [supabase/mcp](https://github.com/supabase/mcp) at commit `f3e9cf1d11` (2026-12-23). We read the code. We did not run it.

Scope: packages/mcp-server-supabase in default stdio configuration (no elicitation, not read-only). 47 tool definitions, 18 change something (storage group off by default; create_edge_function_secret only over --http with a secret URL template). get_logs/query_logs and get_advisors are reads. packages/mcp-server-postgrest also exists in the repo (free REST requests against PostgREST) and was not audited.

## The situation

The first call succeeded, the reply was lost, and the agent sends the same call again with the same input.

| Result of the second call | Tools |
|---|---|
| Done twice | 7 |
| Stays one | 4 |
| Unknown | 3 |
| Depends on the input | 3 |
| Refused | 1 |

## The server itself

- Sends a request again by itself: No. Management API calls go through openapi-fetch 0.13.8, which calls fetch once; the server adds no retry. Feedback calls use one fetch.
- Timeout: none set. None on Management API reads and writes; 10 s on feedback requests and 5 s on the profile read used by feedback.
- Idempotency key: none. No tool accepts or sends a key, although the generated API types show an optional Idempotency-Key header on apply-a-migration.

## Every tool that changes something

| Tool | Second call | Why | Hints | Look first with | Proof |
|---|---|---|---|---|---|
| `create_project` | Done twice | Plain POST with no key or name check; the spec lists no conflict status. Not confirmed in the vendor's docs. | correct | list_projects | [code](https://github.com/supabase/mcp/blob/f3e9cf1d11165998acdf5bc9b54a62ea2008cbd1/packages/mcp-server-supabase/src/platform/api-platform.ts#L158) |
| `create_branch` | Done twice | Plain POST with no existence check; the spec lists no conflict status. Not confirmed in the vendor's docs. | correct | list_branches | [code](https://github.com/supabase/mcp/blob/f3e9cf1d11165998acdf5bc9b54a62ea2008cbd1/packages/mcp-server-supabase/src/platform/api-platform.ts#L736) |
| `merge_branch` | Done twice | A plain POST that starts a workflow run, with nothing to stop a second run; applied migrations may leave the database unchanged. Not confirmed in the vendor's docs. | correct | list_branches | [code](https://github.com/supabase/mcp/blob/f3e9cf1d11165998acdf5bc9b54a62ea2008cbd1/packages/mcp-server-supabase/src/platform/api-platform.ts#L769) |
| `reset_branch` | Done twice | A second reset run starts and drops anything written since the first. Not confirmed in the vendor's docs. | correct | list_branches | [code](https://github.com/supabase/mcp/blob/f3e9cf1d11165998acdf5bc9b54a62ea2008cbd1/packages/mcp-server-supabase/src/platform/api-platform.ts#L786) |
| `rebase_branch` | Done twice | A plain POST that starts a workflow run, with nothing to stop a second run; applied migrations may leave the database unchanged. Not confirmed in the vendor's docs. | correct | list_migrations | [code](https://github.com/supabase/mcp/blob/f3e9cf1d11165998acdf5bc9b54a62ea2008cbd1/packages/mcp-server-supabase/src/platform/api-platform.ts#L803) |
| `submit_feedback` | Done twice | Each call POSTs a new feedback entry. Not confirmed in the vendor's docs. | correct | - | [code](https://github.com/supabase/mcp/blob/f3e9cf1d11165998acdf5bc9b54a62ea2008cbd1/packages/mcp-server-supabase/src/platform/feedback.ts#L63) |
| `create_notebook` | Done twice | Plain POST of name and cells with no name check. Not confirmed in the vendor's docs. | correct | list_notebooks | [code](https://github.com/supabase/mcp/blob/f3e9cf1d11165998acdf5bc9b54a62ea2008cbd1/packages/mcp-server-supabase/src/platform/api-platform.ts#L909) |
| `deploy_edge_function` | Stays one | Deploy is keyed by slug=name, so the second call replaces the function with identical code (a new version number). | safer than needed | get_edge_function | [code](https://github.com/supabase/mcp/blob/f3e9cf1d11165998acdf5bc9b54a62ea2008cbd1/packages/mcp-server-supabase/src/platform/api-platform.ts#L675) |
| `update_storage_config` | Stays one | PATCH with the same fixed values. | safer than needed | get_storage_config | [code](https://github.com/supabase/mcp/blob/f3e9cf1d11165998acdf5bc9b54a62ea2008cbd1/packages/mcp-server-supabase/src/platform/api-platform.ts#L856) |
| `create_edge_function_secret` | Stays one | The server writes nothing: it only reads the secret list and returns a dashboard link; a repeat reports a secret updated in the last 10 minutes as stored. | correct | - | [code](https://github.com/supabase/mcp/blob/f3e9cf1d11165998acdf5bc9b54a62ea2008cbd1/packages/mcp-server-supabase/src/tools/secret-tools.ts#L85) |
| `delete_feedback` | Stays one | A second delete matches no row and returns deleted:false as a normal result. | correct | - | [code](https://github.com/supabase/mcp/blob/f3e9cf1d11165998acdf5bc9b54a62ea2008cbd1/packages/mcp-server-supabase/src/platform/feedback.ts#L105) |
| `delete_notebook` | Refused | The handler first GETs the notebook; after the first delete that read fails. | correct | list_notebooks | [code](https://github.com/supabase/mcp/blob/f3e9cf1d11165998acdf5bc9b54a62ea2008cbd1/packages/mcp-server-supabase/src/tools/notebook-tools.ts#L766) |
| `apply_migration` | Depends on the input | The SQL is sent again with no check of list_migrations and without the Idempotency-Key header the API offers. INSERT/UPDATE x=x+1 style SQL applies twice; a plain CREATE TABLE fails the second time. | correct | list_migrations | [code](https://github.com/supabase/mcp/blob/f3e9cf1d11165998acdf5bc9b54a62ea2008cbd1/packages/mcp-server-supabase/src/platform/api-platform.ts#L261) |
| `execute_sql` | Depends on the input | The query is passed through. INSERT without a unique constraint adds a second row; DDL that already exists errors; SELECT and fixed-value UPDATE leave one state. Read-only mode (off by default) forbids writes. | correct | execute_sql | [code](https://github.com/supabase/mcp/blob/f3e9cf1d11165998acdf5bc9b54a62ea2008cbd1/packages/mcp-server-supabase/src/tools/database-operation-tools.ts#L845) |
| `run_notebook` | Depends on the input | Cells with non-idempotent writes run again. The expected_updated_at check does not stop a repeat, because running does not edit the notebook. Read-only cells have no effect. | correct | get_notebook | [code](https://github.com/supabase/mcp/blob/f3e9cf1d11165998acdf5bc9b54a62ea2008cbd1/packages/mcp-server-supabase/src/tools/notebook-tools.ts#L509) |
| `pause_project` | Unknown | Plain POST with no state check in the server. The API spec does not say whether a second call on a project already in that state succeeds or is refused. | correct | get_project | [code](https://github.com/supabase/mcp/blob/f3e9cf1d11165998acdf5bc9b54a62ea2008cbd1/packages/mcp-server-supabase/src/platform/api-platform.ts#L180) |
| `restore_project` | Unknown | Plain POST with no state check in the server. The API spec does not say whether a second call on a project already in that state succeeds or is refused. | correct | get_project | [code](https://github.com/supabase/mcp/blob/f3e9cf1d11165998acdf5bc9b54a62ea2008cbd1/packages/mcp-server-supabase/src/platform/api-platform.ts#L194) |
| `delete_branch` | Unknown | The branch stays deleted, so there is no second effect; the API spec does not say what a repeat DELETE returns (no 404 listed). | correct | list_branches | [code](https://github.com/supabase/mcp/blob/f3e9cf1d11165998acdf5bc9b54a62ea2008cbd1/packages/mcp-server-supabase/src/platform/api-platform.ts#L755) |

## A fix

- Send the Idempotency-Key header that the management API already offers for migrations, taken from the agent.
- Say in the create tools that a repeat may create a second project or branch.

## Already reported by others

- [apply_migration should accept an optional version parameter](https://github.com/supabase/mcp/issues/241) by astral-horizon-labs (open): Each MCP apply gets a new server-side timestamp version; related to tracking the same migration once.
- [execute_sql in read-only mode keeps destructiveHint: true and openWorldHint: true](https://github.com/supabase/mcp/issues/754) by miro-sedlacek (closed): Annotation mismatch in read-only mode.
- [feat(mcp-server-supabase): add an opt-in upstream guard for Management API calls](https://github.com/supabase/mcp/pull/644) by officialbidisha (closed): Proposed guard after 429/outage, stacked on PR 645 (retry guidance in errors); closed.

## What we are not certain of

- Branch-name and project-name uniqueness on the real API is not documented in what was opened; create_branch could be refused the second time.
- pause, restore, merge and rebase second-call behaviour unsettled.
- delete_branch with soft deletion enabled might accept a second delete.
- Hosted mcp.supabase.com may enable form confirmation and add behaviour not in this package.
- Node's fetch may have its own internal time limit; the server sets none.

Is something wrong here? The proof links point to the exact lines, and we will correct it.
