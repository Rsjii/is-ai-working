# Sentry: what happens when an agent sends the same change twice

Code read: [getsentry/toolkit](https://github.com/getsentry/toolkit) at commit `d3cfa67350` (2026-12-24). We read the code. We did not run it.

Scope: packages/mcp-core tool catalog as served by the MCP server: all 33 catalog tools that change something were read. EXPOSE_ALL_TOOLS is true, so execute_sentry_tool is not registered and is not listed. The CLI and other packages were left out. Sentry's own API behaviour was read from its public server source getsentry/sentry at de17df98; @sentry/api 4.11.0 was inspected from the npm tarball.

## The situation

The first call succeeded, the reply was lost, and the agent sends the same call again with the same input.

| Result of the second call | Tools |
|---|---|
| Stays one | 15 |
| Done twice | 10 |
| Refused | 6 |
| Depends on the input | 2 |

## The server itself

- Sends a request again by itself: Only writes marked safe. Shared transport, up to 2 retries (short delays). 429 is replayed for any method (Sentry rejects it before running). 500/502/503/504 and network errors are replayed for GET/HEAD/OPTIONS and for writes Sentry marks idempotent in @sentry/api; of those the MCP tools reach linking a repository (create_project) and issue link/unlink. Other writes are sent once on 5xx or network failure.
- Timeout: none set. The transport has no timeout; only the MCP client's cancellation aborts a request.
- Idempotency key: none. No tool takes a key and none is sent.

## Every tool that changes something

| Tool | Second call | Why | Hints | Look first with | Proof |
|---|---|---|---|---|---|
| `create_alert_rule` | Done twice | Confirmed in Sentry's backend source: Workflow has no unique constraint on name. | correct | find_alert_rules | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/create-alert-rule.ts#L33) |
| `create_dashboard` | Done twice | On a title conflict Sentry picks an incremented title and saves again, so a second dashboard is created; 409 only after the retries run out. | correct | find_dashboards | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/create-dashboard.ts#L130) |
| `create_dsn` | Done twice | Confirmed in Sentry's backend source: ProjectKey label is not unique. | correct | find_dsns | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/create-dsn.ts#L51) |
| `create_explore_saved_query` | Done twice | Confirmed in Sentry's backend source: ExploreSavedQuery is unique only per prebuilt_id, not per name. | correct | - | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/create-explore-saved-query.ts#L46) |
| `create_metric_monitor` | Done twice | Confirmed in Sentry's backend source: Detector has no unique constraint on name. | correct | find_metric_monitors | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/create-metric-monitor.ts#L79) |
| `create_monitor` | Done twice | Without the optional slug Sentry accepts the repeat and creates another monitor; with slug given the second call is refused because the slug is in use. | correct | find_monitors | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/create-monitor.ts#L239) |
| `create_project` | Done twice | slug is optional; when omitted Sentry derives a free slug, so a second project is created. With an explicit slug the second call gets 409. | correct | find_projects | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/create-project.ts#L194) |
| `create_team` | Done twice | Only the name is sent; Sentry derives a free slug when none is given, so a second team with the same name is created. | correct | find_teams | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/create-team.ts#L44) |
| `create_uptime_monitor` | Done twice | Confirmed in Sentry's backend source: Detector has no unique constraint on name. | correct | find_uptime_monitors | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/create-uptime-monitor.ts#L114) |
| `submit_feedback_to_sentry_team` | Done twice | Each call captures a new feedback event; nothing deduplicates. | correct | - | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/submit-feedback-to-sentry-team.ts#L117) |
| `add_team_to_project` | Stays one | The handler lists the project's teams first and returns without writing if the team is already there. | correct | find_teams | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/add-team-to-project.ts#L71) |
| `analyze_issue_with_seer` | Stays one | A run is started only if none exists or the last one errored; otherwise the existing run is returned. A run that has errored in between is started again. | safer than needed | get_issue_details | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/analyze-issue-with-seer.ts#L110) |
| `approve_snapshot` | Stays one | Sentry answers 200 'Already approved' and the tool reports already_approved as success. | correct | - | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/approve-snapshot.ts#L61) |
| `delete_uptime_monitor` | Stays one | Sentry answers 404 for the already deleted item and the @sentry/api 4.11.0 call accepts 404 (allowStatuses [404]), so the repeat reports success. | correct | find_uptime_monitors | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/delete-uptime-monitor.ts#L60) |
| `delete_monitor_environment` | Stays one | Sentry answers 404 for the already deleted item and the @sentry/api 4.11.0 call accepts 404 (allowStatuses [404]), so the repeat reports success. | correct | get_monitor_details | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/delete-monitor-environment.ts#L63) |
| `link_issue` | Stays one | The API's 201 versus other status tells new from existing; the tool returns already_linked as success. | correct | get_issue_details | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/api-client/client.ts#L4085) |
| `unlink_issue` | Stays one | A missing link is returned as not_linked, a success result. | correct | get_issue_details | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/unlink-issue.ts#L29) |
| `onboarding_status_update` | Stays one | Sentry applies the update to the stored run state: the same stage and status again changes nothing. | correct | - | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/onboarding-status-update.ts#L168) |
| `update_alert_rule` | Stays one | Reads the alert, merges, and PUTs; connections are sets. Trigger or action groups sent without IDs are recreated with new component IDs but the same content. | safer than needed | get_alert_rule | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/update-alert-rule.ts#L244) |
| `update_metric_monitor` | Stays one | Reads the monitor, merges, and PUTs; conditions without IDs are recreated with identical content. | safer than needed | get_metric_monitor_details | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/update-metric-monitor.ts#L61) |
| `update_attribute` | Stays one | PUT of the same context. | correct | search_attributes | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/update-attribute.ts#L138) |
| `update_dsn` | Stays one | PUT of the same values. | correct | find_dsns | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/update-dsn.ts#L221) |
| `update_explore_saved_query` | Stays one | PUT of the same values. | correct | - | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/update-explore-saved-query.ts#L88) |
| `update_uptime_monitor` | Stays one | PUT of the same values. | correct | get_uptime_monitor_details | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/update-uptime-monitor.ts#L148) |
| `update_project` | Stays one | Same values again. After a slug change the second call still names the old slug, so it errors or is redirected; no second effect either way. | safer than needed | find_projects | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/update-project.ts#L84) |
| `add_issue_note` | Refused | Sentry refuses a comment the same user already posted on the issue (400), so the repeat adds nothing and the agent is told it failed. | correct | get_issue_activity | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/add-issue-note.ts#L93) |
| `remove_team_from_project` | Refused | The handler checks the team is still assigned and raises an error if not. | correct | find_teams | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/remove-team-from-project.ts#L73) |
| `delete_alert_rule` | Refused | Sentry marks the object pending deletion and hides it, so the second DELETE finds nothing. | correct | find_alert_rules | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/delete-alert-rule.ts#L56) |
| `delete_metric_monitor` | Refused | The handler reads the monitor first, and a deleted monitor is no longer returned. | correct | find_metric_monitors | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/delete-metric-monitor.ts#L35) |
| `delete_dashboard` | Refused | The handler fetches the dashboard before deleting; the second fetch is not found. | correct | find_dashboards | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/delete-dashboard.ts#L58) |
| `delete_attribute_context` | Refused | Sentry returns 404 when no context matches, which the second call gets. | correct | search_attributes | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/delete-attribute-context.ts#L99) |
| `update_dashboard` | Depends on the input | With addWidgets: the widgets are added a second time (done twice). With removeWidgets or a change to a removed widget: unknown widget error. Title, filters and widget changes only: same state (stays one). | correct | get_dashboard_details | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/update-dashboard.ts#L81) |
| `update_issue` | Depends on the input | status, assignee, priority: compared with current state (stays one). ignoreDurationMinutes: the current state reads as 'until a date', so it is sent again and the window restarts from now. | safer than needed | get_issue_details | [code](https://github.com/getsentry/toolkit/blob/d3cfa6735051566592504c640bcd9c9c5375c137/packages/mcp-core/src/tools/catalog/update-issue.ts#L1102) |

## A fix

- When no slug is given, return the project that already has this name, or ask for a slug, so a repeat is refused instead of making a second project.
- Use the wording of `create_metric_monitor` ("may have partially succeeded") on the other create tools.

## Already reported by others

- [stdio MCP server: tool calls wait forever when the Sentry API stops responding (no request timeout)](https://github.com/getsentry/toolkit/issues/3399) by ar70n (open): Confirms no request timeout.
- [fix(mcp): time out stalled stdio API requests](https://github.com/getsentry/toolkit/pull/3415) by A1phaCat (open): Would add a 30 s timeout over stdio.
- [analyze_issue_with_seer polls for up to 5 minutes, past the 60s default MCP client request timeout](https://github.com/getsentry/toolkit/issues/3165) by sentry-junior[bot] (open): Real reports of lost replies on a write tool.
- [fix(mcp): Treat duplicate issue reason comments as idempotent success](https://github.com/getsentry/toolkit/pull/1817) by sentry[bot] (merged): Fixed retried update_issue reporting the reason comment as failed. add_issue_note has no such handling.
- [feat(api-client): Share Sentry's idempotent writes with MCP and bump @sentry/api](https://github.com/getsentry/toolkit/pull/1820) by sentry-junior[bot] (merged): Introduced retries of writes Sentry marks idempotent.

## What we are not certain of

- Behaviour of the Sentry API is read from getsentry/sentry master, which may differ from a self-hosted version.
- create_alert_rule, create_metric_monitor, create_dsn, create_uptime_monitor 'two': no uniqueness seen, per-organization limits not ruled out.
- delete_alert_rule second call: the handler's scope validation may or may not read the alert; the 404 rests on Sentry hiding pending-deletion objects.
- link_issue for native integrations: that Sentry answers 200 and not an error on a repeat comes from the client code's 201 check.

Is something wrong here? The proof links point to the exact lines, and we will correct it.
