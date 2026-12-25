# Grafana: what happens when an agent sends the same change twice

Code read: [grafana/mcp-grafana](https://github.com/grafana/mcp-grafana) at commit `bcf087c4fe` (2026-12-18). We read the code. We did not run it.

Scope: All registered tools in tools/ read for hints (about 156 tool names, plus the app-only viz renderer); 37 can change something or pass free input and are listed. No Sift tools exist at this commit. Off by default (not in --enabled-tools): agento11y_manage_*, ask_assistant, query_sql, query_influxdb, error_tracking_*_write, the notebook tools. render_grafana_app and save_chart appear only for MCP Apps hosts. --disable-write removes write tools. Read-only-hinted tools left out, including run_panel_query (see doubts).

## The situation

The first call succeeded, the reply was lost, and the agent sends the same call again with the same input.

| Result of the second call | Tools |
|---|---|
| Depends on the input | 18 |
| Done twice | 9 |
| Refused | 6 |
| Stays one | 3 |
| Unknown | 1 |

## The server itself

- Sends a request again by itself: In some tools. (1) All BuildTransport clients retry HTTP 429 for any method (2 retries, wait up to 10 s), and 503 with Retry-After only for GET/PUT/DELETE. (2) ask_assistant re-sends its POST up to 3 attempts on 429/502/503/504 or a timeout before the stream opens. (3) OnCall public API (default, no on-behalf-of token): amixr client wraps retryablehttp with its default 4 retries on network errors and 429/5xx, POST included; the server does not set another policy.
- Timeout: 30 s on most clients; Incident 60 s; ask_assistant 5 min; some clients none. 30 s (--grafana-timeout) for the Grafana OpenAPI, Kubernetes, alerting, data source query, API request, notebooks and Error Tracking clients. Incident client keeps incident-go 60 s. No client timeout for snapshot, plugin install, short URL, Agent Observability, OnCall proxy and OnCall public clients.
- Idempotency key: none. No write tool takes an idempotency key or request id, and none is sent. Some tools take an optional caller-chosen uid/key (folder, alert rule, contact point, snapshot, test suite), which blocks a duplicate only if the agent sets it.

## Every tool that changes something

| Tool | Second call | Why | Hints | Look first with | Proof |
|---|---|---|---|---|---|
| `create_annotation` | Done twice | Confirmed in Grafana's source: the handler saves the annotation with no duplicate check. | correct | get_annotations | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/annotations.go#L121) |
| `create_folder` | Done twice | Without uid a second folder is created; the docs list 409 only for the same uid. That duplicate titles are allowed is not confirmed in the vendor's docs. | correct | search_folders | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/folder.go#L32) |
| `alerting_routing_write` | Done twice | Confirmed in Grafana's source: a second POST with the same name adds another integration to the contact point. With uid it is refused. | correct | alerting_manage_routing | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/alerting_contact_points.go#L49) |
| `create_incident` | Done twice | Confirmed by the vendor's own server code, which says retrying the create would open a second incident. | correct | list_incidents | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/incident.go#L209) |
| `add_activity_to_incident` | Done twice | Plain AddActivity call, so the note is added again. Not confirmed in the vendor's docs. | correct | get_incident | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/incident.go#L255) |
| `create_snapshot` | Done twice | Without the optional key each POST makes a new snapshot; the docs describe key as optional and only the key is unique. | correct | list_snapshots | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/snapshot.go#L183) |
| `create_notebook` | Done twice | Sends metadata.generateName, so every call gets a new name. | correct | search_notebooks | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/notebooks.go#L547) |
| `save_chart` | Done twice | Existing dashboard: it re-reads and appends another panel. New dashboard or notebook by title: a second one is created. | correct | get_dashboard_by_uid / search_dashboards | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/save_chart.go#L353) |
| `ask_assistant` | Done twice | Each call sends a new message with a fresh messageId. Not confirmed in the vendor's docs. | correct | - | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/assistant.go#L417) |
| `update_annotation` | Stays one | PATCH by ID with the same values leaves the same annotation. | safer than needed | get_annotations | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/annotations.go#L182) |
| `update_datasource` | Stays one | Reads the current data source (including its version), overlays the given fields and writes it back; repeating writes the same values (version counter moves). | correct | get_datasource | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/datasources.go#L567) |
| `update_incident` | Stays one | Each call sets absolute values; repeating leaves the same incident. Whether the Incident backend adds another timeline entry is not visible here. | correct | get_incident | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/incident.go#L354) |
| `delete_annotation` | Refused | DELETE by ID; the docs say Delete answers 404 when the annotation does not exist. | safer than needed | get_annotations | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/annotations.go#L223) |
| `create_datasource` | Refused | Names are unique per org: Grafana source returns "data source with the same name already exists". The first step (only type) creates nothing. | safer than needed | get_datasource | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/datasources.go#L339) |
| `update_alert_group` | Refused | Default (service account token, public API): the OnCall source refuses a repeat ("Can't acknowledge an acknowledged alert group", same for the other three). On-behalf-of tokens use the internal API, where repeating acknowledge or resolve has no such check (success, same state) and unacknowledge/unresolve are refused. | safer than needed | get_alert_group | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/oncall.go#L720) |
| `install_plugin` | Refused | Same version already installed: Grafana source returns 409 "Plugin already installed". Without version nothing is installed. | contradicts the code | get_plugin | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/plugins.go#L219) |
| `delete_snapshot` | Refused | The key is gone after the first delete; any non-200 is returned as an error. The docs page does not state the repeat answer. | safer than needed | list_snapshots | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/snapshot.go#L209) |
| `delete_notebook` | Refused | DELETE by UID; the notebook is gone, so the API answers not found, which the helper returns as an error. | safer than needed | search_notebooks | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/notebooks.go#L887) |
| `update_dashboard` | Depends on the input | Patch 'replace': one. Patch append ('/- ') : two (the panel/variable is appended again, because patch mode re-reads and forces overwrite). Patch remove by array index: two (the next element is removed). Full JSON without uid: two (new dashboard). Full JSON with uid and a stale or missing version, overwrite false: error. With overwrite true: one. | correct | get_dashboard_by_uid / search_dashboards | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/dashboard.go#L513) |
| `alerting_rules_write` | Depends on the input | create (Grafana): two, because rule_uid is optional and Grafana dropped the unique title index; with rule_uid the second call should be refused. create (managed_by=datasource): error, same title in the group is refused. update: one. delete: stays one (Grafana's single delete is idempotent). | correct | alerting_rules_read | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/alerting_manage_rules_handlers.go#L485) |
| `alerting_silences_write` | Depends on the input | create: two (POST without ID gets a new UUID). update: one if the first call updated in place; two if the first call had to replace the silence (changed matchers or start time), because the old ID is then expired and the same call creates one more silence. delete: stays one (expiring an expired silence returns nil upstream). Upstream Alertmanager source; Grafana uses its own fork. | correct | alerting_silences_read | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/alerting_silences.go#L348) |
| `generate_deeplink` | Depends on the input | Without shorten: nothing is written (stays one). With shorten=true: two, each POST inserts a new short URL row with a new uid (Grafana source). | correct | - | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/navigation.go#L252) |
| `update_notebook` | Depends on the input | Full spec: one. Patch 'replace': one. Patch append ('/- ') : two. Patch remove by index: two (next element goes). With expectedResourceVersion the second call is refused (refused). | correct | get_notebook_by_uid | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/notebooks.go#L659) |
| `grafana_api_request` | Depends on the input | GET: one. POST that creates: two. PUT: normally one. PATCH/DELETE: depends on the endpoint. | correct | grafana_api_request (GET) | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/api.go#L135) |
| `query_sql` | Depends on the input | SELECT: one. INSERT or other writes: two if the data source credentials allow writes. | correct | query_sql | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/sql_tools.go#L169) |
| `query_influxdb` | Depends on the input | Reads: one. Flux to() writes points again; InfluxQL DELETE/DROP end in the same state. | correct | query_influxdb | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/influxdb.go#L201) |
| `query_datasource` | Depends on the input | Read queries change nothing. A writing query (SQL INSERT, Flux to()) runs again, if credentials allow. | contradicts the code | query_datasource | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/query_datasource.go#L873) |
| `render_grafana_app` | Depends on the input | Same as query_datasource: reads change nothing, writing queries run twice. | contradicts the code | query_datasource | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/app.go#L177) |
| `error_tracking_errors_write` | Depends on the input | update (status/review): one, it reads first and skips what is already set. add_assignee: stays one (PUT). delete_assignee: state one, answer unknown. create_comment: two. update_comment: one. delete_comment: state one, answer unknown. | correct | error_tracking_errors_read | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/errortracking_errors.go#L554) |
| `error_tracking_heatmaps_write` | Depends on the input | create: two (plain POST; a backend unique-name rule is not visible). update: one. delete: by name the second call fails at lookup (refused). | correct | error_tracking_heatmaps_read | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/errortracking_heatmaps.go#L136) |
| `error_tracking_projects_write` | Depends on the input | create: two (plain POST; a backend unique-name rule is not visible). update: one. | correct | error_tracking_projects_read | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/errortracking_projects.go#L234) |
| `agento11y_manage_evaluators` | Depends on the input | upsert_evaluator: error (re-using a version returns 409, per the tool schema). delete_evaluator: soft delete, repeat answer unknown. fork_template: unknown (backend not public). test_evaluator: nothing persisted (stays one). | correct | agento11y_manage_evaluators | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/agento11y_eval_types.go#L185) |
| `agento11y_manage_eval_rules` | Depends on the input | create_rule / create_guard: caller-chosen rule_id, so no second object is expected, but the repeat answer is unknown. update_rule, update_guard: one. delete_rule, delete_guard: state one, answer unknown. preview_rule: nothing persisted. | correct | agento11y_manage_eval_rules | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/agento11y_eval_handlers.go#L293) |
| `agento11y_manage_eval_collections` | Depends on the input | create_collection: two (server-assigned UUID). save_conversation: one record (saved_id derived from conversation_id), repeat answer unknown. add_collection_members: one. update_collection: one. delete and remove operations: stays one (the code says the API is idempotent). | correct | agento11y_manage_eval_collections | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/agento11y_eval_collections_handlers.go#L162) |
| `agento11y_manage_experiments` | Depends on the input | update: stays one (sets the given fields). cancel: cannot run twice, but whether a repeat succeeds or errors is unknown. | correct | agento11y_manage_experiments | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/agento11y_experiments_handlers.go#L287) |
| `agento11y_manage_test_suites` | Depends on the input | create_suite: two without suite_id, error with it. update_suite: one. create_draft_version, publish_version: unknown (backend not public). upsert_test_case: one with test_case_id, without it a second case is likely (unknown). delete_test_case: error (404 when already gone, per code comment). | correct | agento11y_manage_test_suites | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/agento11y_test_suites_types.go#L183) |
| `error_tracking_sourcemaps_write` | Unknown | DELETE by release filter, so nothing can be doubled, but whether a repeat succeeds or errors is not in the server code and the backend is not public. | correct | error_tracking_sourcemaps_read | [code](https://github.com/grafana/mcp-grafana/blob/bcf087c4fed4e91889d76d81a54f5e70d4884b42/tools/errortracking_sourcemaps.go#L113) |

## A fix

- Accept a caller-supplied key on `create_incident`, or return an open incident with the same title. The server's own comment already notes that a retry would open a second one.
- Do not mark `query_datasource` as idempotent when the query can write.
- Limit the resend in the OnCall client to reads.

## Already reported by others

- [fix(dashboard): prevent silent lost updates on dashboard saves (GF-01/GF-19)](https://github.com/grafana/mcp-grafana/pull/1518) by rafe-walker (open): Says patch mode forces overwrite: true; proposes version checks and expectedVersion.
- [feat: retry rate-limited Grafana requests, honouring Retry-After](https://github.com/grafana/mcp-grafana/pull/1613) by sd2k (merged): The 429 retry layer; notes a 429 in ask_assistant can now take up to 3 x 3 requests.
- [Opt-in user approval before destructive tools run (MCP elicitation)](https://github.com/grafana/mcp-grafana/issues/1979) by Panahifarah (open): Asks for a server-side check on destructive tools.
- [feat: write tools echo their result to remove verify reads](https://github.com/grafana/mcp-grafana/pull/1520) by rafe-walker (open): Would echo what was written, which affects what an agent knows after a write.
- [fix(incident): mark update_incident as destructive](https://github.com/grafana/mcp-grafana/pull/1427) by sd2k (merged): Earlier hint correction.
- [fix(tools): align tool descriptions and annotations with behaviour](https://github.com/grafana/mcp-grafana/pull/1511) by sd2k (merged): Earlier hint and description corrections.

## What we are not certain of

- Backend behaviour from grafana/grafana, grafana/oncall (archived) and prometheus/alertmanager main source; the deployed Grafana Cloud/IRM and Grafana's Alertmanager fork may differ.
- The OnCall public API source refuses service account users for acknowledge/resolve; whether the default token type works there at all was not settled.
- Incident, Agent Observability and Error Tracking backends are not public; their rows rest on request shape and code comments.
- run_panel_query is marked read-only but runs saved panel queries (SQL included) on the data source; whether a writing query gets through was not checked, so it is not listed.
- Dashboard and folder title uniqueness: docs name only uid conflicts; no live check.
- after_timeout says_unknown for ask_assistant only holds once a contextId has been received.

Is something wrong here? The proof links point to the exact lines, and we will correct it.
