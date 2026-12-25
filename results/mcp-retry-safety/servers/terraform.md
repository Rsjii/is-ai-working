# Terraform: what happens when an agent sends the same change twice

Code read: [hashicorp/terraform-mcp-server](https://github.com/hashicorp/terraform-mcp-server) at commit `5eceab4197` (2026-12-16). We read the code. We did not run it.

Scope: All changing tools of the TFE and Search groups: 24 (22 with names that say write, plus get_sentinel_mock which creates a record). Registry tools and other reads left out. The default stdio server is the official-SDK one (pkg/mcp-official), used for handlers and hints; HTTP mode uses pkg/mcp-mark3labs with pkg/tools. Default toolsets are only 'registry', so all these need --toolsets and a token; action_run, delete_project, delete_team, delete_workspace_safely and force_unlock_workspace also need ENABLE_TF_OPERATIONS=true. mark3labs hint defaults and handler differences for the HTTP build were not re-checked tool by tool.

## The situation

The first call succeeded, the reply was lost, and the agent sends the same call again with the same input.

| Result of the second call | Tools |
|---|---|
| Refused | 14 |
| Stays one | 6 |
| Depends on the input | 2 |
| Done twice | 2 |

## The server itself

- Sends a request again by itself: Deletes, not creates. Own retryablehttp client, RetryMax 3: network errors and 502/503/504 are retried only for GET/HEAD/OPTIONS/PUT/DELETE, so deletes are re-sent but POST and PATCH are not. 429 with x-ratelimit-reset is retried for any method, and go-tfe on top retries 429 up to 30 times (a 429 was not processed). go-tfe's 5xx retry is explicitly off. A circuit breaker fails calls fast during outages.
- Timeout: 10 s per HTTP attempt; 2 min per tool call. MCP_TOOL_CALL_TIMEOUT changes the 2 min (official server). In HTTP mode the server WriteTimeout is 30 s.
- Idempotency key: none. No tool takes a key and none is sent.

## Every tool that changes something

| Tool | Second call | Why | Hints | Look first with | Proof |
|---|---|---|---|---|---|
| `create_variable_in_variable_set` | Done twice | Plain POST with no key or check; a duplicate key may well be refused, but that is not confirmed in the vendor's docs. | correct | - | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/variable_set_variables_create_tool.go#L120) |
| `execute_search_query` | Done twice | Each call POSTs a new query. Not confirmed in the vendor's docs. | correct | - | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/tools/search/execute_search_query.go#L249) |
| `add_team_member` | Stays one | Adds a membership relationship; a user cannot be a member twice. No docs statement on whether the repeat returns success or an error. | safer than needed | get_team | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/teams_add_member_tool.go#L93) |
| `create_workspace_tags` | Stays one | PATCH on tag bindings keyed by tag key: the same keys and values again leave the same set. | safer than needed | read_workspace_tags | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/tags_create_tool.go#L88) |
| `update_workspace_variable` | Stays one | PATCH of the same values to the same variable ID. | contradicts the code | list_workspace_variables | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/workspace_variables_update_tool.go#L147) |
| `attach_variable_set_to_workspaces` | Stays one | Adds relationships; an attached set cannot be attached a second time. | safer than needed | list_variable_sets | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/variable_sets_attach_tool.go#L70) |
| `detach_variable_set_from_workspaces` | Stays one | DELETE of relationships; the second call leaves them detached. Whether the API answers success or an error is not documented. | safer than needed | list_variable_sets | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/variable_sets_detach_tool.go#L70) |
| `attach_policy_set_to_workspaces` | Stays one | Adds relationships; the same workspace cannot be attached twice. | safer than needed | list_workspace_policy_sets | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/policies_attach_tool.go#L63) |
| `action_run` | Refused | All three actions: the API documents 409 when the run is not in a state that allows apply, discard or cancel. Cancel is asynchronous, so a very fast repeat may be accepted again with the same end state. | correct | get_run_details | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/runs_action_tool.go#L93) |
| `create_workspace` | Refused | Workspace names are unique in the organization, so the second POST is refused. | correct | get_workspace_details | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/workspaces_create_tool.go#L134) |
| `create_no_code_workspace` | Refused | Same workspace name uniqueness: the second create is refused. | correct | get_workspace_details | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/workspaces_create_no_code_tool.go#L126) |
| `delete_workspace_safely` | Refused | The handler reads the workspace by ID first; after the first delete the read fails. | correct | get_workspace_details | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/workspaces_delete_tool_safely.go#L53) |
| `force_unlock_workspace` | Refused | The handler rejects a workspace that is not locked. If someone took a new lock in between, the repeat would remove that new lock. | correct | get_workspace_details | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/workspaces_force_unlock_tool.go#L60) |
| `create_project` | Refused | Project names must be unique within the organization. | correct | list_terraform_projects | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/projects_create_tool.go#L118) |
| `delete_project` | Refused | DELETE of an ID that is already gone returns not found, which go-tfe turns into an error. | correct | list_terraform_projects | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/projects_delete_tool.go#L52) |
| `create_team` | Refused | Team names must be unique in the organization. | correct | list_teams | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/teams_create_tool.go#L95) |
| `delete_team` | Refused | DELETE of an ID that is already gone returns not found. | correct | list_teams | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/teams_delete_tool.go#L52) |
| `grant_team_access` | Refused | The vendor client's own test expects an error when the team already has access, and the API answers 'Team has already been taken'. Project access is assumed to behave the same. | correct | - | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/teams_grant_access_tool.go#L111) |
| `create_workspace_variable` | Refused | The API refuses a duplicate key with 'Key has already been taken' (seen in the vendor's own provider repo). | correct | list_workspace_variables | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/workspace_variables_create_tool.go#L126) |
| `create_variable_set` | Refused | The API refuses a duplicate name with 'Name has already been taken' (seen in the vendor's own provider repo). | correct | list_variable_sets | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/variable_sets_create_tool.go#L87) |
| `delete_variable_in_variable_set` | Refused | DELETE of a variable ID that is already gone returns not found. | correct | list_variable_sets | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/variable_set_variables_delete_tool.go#L59) |
| `get_sentinel_mock` | Refused | Each call POSTs a plan export. The API returns 422 if one of that type is already pending or downloadable for the plan, so the repeat after a lost reply fails and the agent does not get the data. | contradicts the code | - | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/plans_get_sentinel_mock_tool.go#L65) |
| `create_run` | Depends on the input | plan_only, or any run_type while the first run holds no lock (not started yet, or already finished): a second run is created (POST runs, no key). Default plan_and_apply once the first run is in progress: that run locks the workspace and the server refuses the second call itself. The API alone would accept it and queue it. | correct | list_runs | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/runs_create_tool.go#L160) |
| `update_workspace` | Depends on the input | Without new_name the same PATCH sets the same values (stays one). With new_name the second call looks up the old name and fails (refused). | contradicts the code | get_workspace_details | [code](https://github.com/hashicorp/terraform-mcp-server/blob/5eceab4197f1baa9c3fecfbeb28c843d298c9c8d/pkg/mcp-official/tools/tfe/workspaces_update_tool.go#L138) |

## A fix

- Little to change: most creates are refused by unique names, and the client does not resend POST or PATCH after a dropped connection. This is the pattern we would point others to.
- Correct the hint on `get_sentinel_mock`: it creates an export, so it is not read-only.

## Already reported by others

- [fail fast on hcpt outages instead of retrying for minutes](https://github.com/hashicorp/terraform-mcp-server/pull/689) by jaylonmcshan19-x (merged): Turned off go-tfe's 30x 5xx retry and limited retries to requests safe to send twice.
- [add a circuit breaker for hcpt/tfe calls](https://github.com/hashicorp/terraform-mcp-server/pull/692) by jaylonmcshan19-x (merged): Changes what the agent sees during outages.
- [keep the tool call timeout under the 60s client default](https://github.com/hashicorp/terraform-mcp-server/pull/693) by jaylonmcshan19-x (open): Says HTTP tool calls over 30 s are cut by WriteTimeout and the client gets EOF, i.e. a lost reply.
- [Tool errors discard the upstream HTTP status](https://github.com/hashicorp/terraform-mcp-server/issues/629) by alexsomesan (closed): The agent could not tell failure kinds apart from the error text.

## What we are not certain of

- create_variable_in_variable_set counts as done twice because the server sends a plain create; the API may well refuse a duplicate key.
- create_run: that an in-progress run sets the 'locked' flag the server checks is read from the run docs sentence, not tested.
- delete_* 'error' rests on REST not-found behaviour, not a docs sentence.
- idempotentHint is unset on every tool; in go-sdk the false values are omitted on the wire.

Is something wrong here? The proof links point to the exact lines, and we will correct it.
