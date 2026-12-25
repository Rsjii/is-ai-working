# Chrome DevTools: what happens when an agent sends the same change twice

Code read: [ChromeDevTools/chrome-devtools-mcp](https://github.com/ChromeDevTools/chrome-devtools-mcp) at commit `264c4c889c` (2026-12-24). We read the code. We did not run it.

Scope: Read src/tools (plus McpContext, McpPage, ToolHandler and, for the locator, puppeteer 26.3.0). 46 tools that change something, including flag-gated ones: experimentalVision (click_at), network mocks, extensions, PWA, WebAuthn, WebMCP, third-party, devtoolsComments, memoryDebugging, --slim (screenshot, navigate, evaluate). Read/list/analyze tools and wait_for were left out.

## The situation

The first call succeeded, the reply was lost, and the agent sends the same call again with the same input.

| Result of the second call | Tools |
|---|---|
| Stays one | 21 |
| Done twice | 10 |
| Refused | 7 |
| Depends on the input | 7 |
| Unknown | 1 |

## The server itself

- Sends a request again by itself: One install step. install_pwa is sent a second time on 'Couldn't fetch install info'. Puppeteer's locator (click, fill, hover) retries its whole chain every 100 ms until the timeout; after a failed click the handle is disposed, so a second dispatch is not expected (not tested).
- Timeout: actions 5 s, navigation 10 s, extension install/uninstall 30 s, protocol default 180 s. Action and navigation defaults are scaled by CPU and network emulation. Navigation tools accept a timeout argument; slim navigate uses 30 s.
- Idempotency key: none. No tool takes a request id or key.

## Every tool that changes something

| Tool | Second call | Why | Hints | Look first with | Proof |
|---|---|---|---|---|---|
| `click` | Done twice | A second click event is dispatched. A native <option> is selected by value instead (stays one). | correct | take_snapshot | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/input.ts#L197) |
| `click_at` | Done twice | A second click event is dispatched. | correct | take_snapshot | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/input.ts#L243) |
| `type_text` | Done twice | Keys are typed again, so text is appended and Enter submits again. | correct | take_snapshot | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/input.ts#L487) |
| `drag` | Done twice | The drag is performed again. | correct | take_snapshot | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/input.ts#L526) |
| `press_key` | Done twice | A new key event each call. | correct | take_snapshot | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/input.ts#L704) |
| `new_page` | Done twice | Every call opens another tab; no check for the same URL. | correct | list_pages | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/pages.ts#L166) |
| `trigger_extension_action` | Done twice | The action is triggered again; no state check. | correct | - | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/extensions.ts#L110) |
| `lighthouse_audit` | Done twice | A second audit runs and, without outputDirPath, writes new temporary reports. | correct | - | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/lighthouse.ts#L245) |
| `launch_pwa` | Done twice | Each call launches again. Whether Chrome reuses the window depends on the app's launch handler. | correct | list_pages | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/pwa.ts#L147) |
| `screenshot` | Done twice | Without the optional filePath every call saves a new temporary PNG; with filePath the same file is rewritten. | correct | - | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/slim/tools.ts#L36) |
| `hover` | Stays one | Same pointer state. | safer than needed | take_snapshot | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/input.ts#L288) |
| `fill` | Stays one | The field is set to the given value, not appended. | safer than needed | take_snapshot | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/input.ts#L451) |
| `fill_form` | Stays one | Every field is set to a target value. | safer than needed | take_snapshot | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/input.ts#L572) |
| `upload_file` | Stays one | The same files are set again; a page that auto-uploads on change may upload again. | safer than needed | take_snapshot | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/input.ts#L636) |
| `select_page` | Stays one | Selecting the same page again. | contradicts the code | list_pages | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/pages.ts#L67) |
| `resize_page` | Stays one | Same size again. | safer than needed | list_pages | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/pages.ts#L417) |
| `emulate` | Stays one | Each call replaces the settings with the given ones. | safer than needed | - | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/emulation.ts#L137) |
| `open_devtools` | Stays one | Opening DevTools for a page that has it returns the same window. | contradicts the code | - | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/comments.ts#L37) |
| `reveal_in_devtools` | Stays one | Reveals the same target. | contradicts the code | - | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/comments.ts#L285) |
| `install_extension` | Stays one | Same path installs over itself (reload_extension is implemented as this very call). | safer than needed | list_extensions | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/extensions.ts#L29) |
| `reload_extension` | Stays one | Reloaded again to the same state; its startup code runs again. | safer than needed | list_extensions | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/extensions.ts#L90) |
| `set_logpoints` | Stays one | Declarative: the list replaces the set. | safer than needed | list_console_messages | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/logpoints.ts#L43) |
| `take_heapsnapshot` | Stays one | The same required path is overwritten. | safer than needed | - | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/memory.ts#L81) |
| `get_network_request` | Stays one | Same file paths are overwritten; without paths nothing is stored. | safer than needed | list_network_requests | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/network.ts#L174) |
| `mock_network` | Stays one | The mock with the same route and type is updated, not added. | safer than needed | mock_network | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/network.ts#L348) |
| `remove_network_mock` | Stays one | Reports 'Removed 0 network mocks.' as success. | safer than needed | mock_network | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/network.ts#L381) |
| `install_pwa` | Stays one | The app is identified by its manifest ID and Chromium's handler has no already-installed refusal, so it stays installed once. | correct | get_os_app_state | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/pwa.ts#L81) |
| `take_screenshot` | Stays one | By default the image is only returned and with filePath the same file is rewritten. Only an image of 2 MB or more without filePath makes a new temp file. | correct | - | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/screenshot.ts#L306) |
| `take_snapshot` | Stays one | Same filePath is overwritten. | safer than needed | - | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/snapshot.ts#L44) |
| `configure_webauthn` | Stays one | The existing authenticator is kept when options match; enabled=false removes all. | safer than needed | configure_webauthn | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/webauthn.ts#L61) |
| `navigate` | Stays one | Same URL, loaded again. | safer than needed | screenshot | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/slim/tools.ts#L98) |
| `close_page` | Refused | Page ids are never reused, so the closed id does not resolve; another tab cannot be hit. | correct | list_pages | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/pages.ts#L94) |
| `handle_dialog` | Refused | The first call clears the dialog; the second throws 'No open dialog found' (unless a new dialog opened, which it would then answer). | correct | take_snapshot | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/pages.ts#L449) |
| `uninstall_extension` | Refused | The server's own text says a retry fails with 'could not find extension'. | correct | list_extensions | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/extensions.ts#L49) |
| `close_heapsnapshot` | Refused | Second call throws '... was not loaded.' | correct | - | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/memory.ts#L288) |
| `performance_stop_trace` | Refused | 'no active performance trace recording to stop' (as response text, not flagged isError). | correct | performance_analyze_insight | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/performance.ts#L173) |
| `screencast_start` | Refused | 'a screencast recording is already in progress' (response text). | correct | screencast_stop | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/screencast.ts#L79) |
| `screencast_stop` | Refused | 'no active screencast recording to stop'; the path from the first reply is lost. | correct | - | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/screencast.ts#L157) |
| `navigate_page` | Depends on the input | type=url or reload: stays one (same place, page requested again). type=back or forward: two (moves one more step). | correct | list_pages | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/pages.ts#L324) |
| `evaluate_script` | Depends on the input | Arbitrary JavaScript: reads are one, clicks, POSTs or appends are two. | correct | take_snapshot | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/script.ts#L146) |
| `resolve_devtools_comment` | Depends on the input | With replyText the reply is pushed onto the thread again (done twice); without it the thread just stays resolved (stays one). | correct | get_devtools_comments | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/comments.ts#L181) |
| `performance_start_trace` | Depends on the input | autoStop=true (default): a second full trace runs and replaces the first (done twice). autoStop=false: refused, 'a performance trace is already running' (refused). | correct | - | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/performance.ts#L96) |
| `execute_3p_developer_tool` | Depends on the input | The page's tool decides. | correct | take_snapshot | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/thirdPartyDeveloper.ts#L160) |
| `execute_webmcp_tool` | Depends on the input | The page's tool decides. | correct | take_snapshot | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/webmcp.ts#L59) |
| `evaluate` | Depends on the input | Arbitrary JavaScript. | correct | screenshot | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/slim/tools.ts#L124) |
| `uninstall_pwa` | Unknown | No state check in the server; Chrome's answer for an already removed app is not documented here. | correct | get_os_app_state | [code](https://github.com/ChromeDevTools/chrome-devtools-mcp/blob/264c4c889c22aea63ea6f0b068f6f547ca756e43/src/tools/pwa.ts#L112) |

## A fix

- When a click times out, say that the click may already have been sent. The extension tools already do this well.

## Already reported by others

- [install_extension / uninstall_extension abandon the operation at 30 s and leave the timer uncleared](https://github.com/ChromeDevTools/chrome-devtools-mcp/issues/3607) by amirkhakshour (closed): Reported that a failed-looking install may still succeed; the current timeout text comes from this.
- [fix(extensions): clear the deadline timer and report timeouts honestly](https://github.com/ChromeDevTools/chrome-devtools-mcp/pull/3611) by amirkhakshour (merged): The fix: the only timeout text here that says the action may still complete.
- [`fill` on a non-fillable element waits 5 s and reports a timeout instead of saying it cannot be filled](https://github.com/ChromeDevTools/chrome-devtools-mcp/issues/2993) by coygeek (closed): Same 'did not become interactive' message; maintainer: working as expected.
- [lighthouse_audit and take_memory_snapshot incorrectly annotated with readOnlyHint: true](https://github.com/ChromeDevTools/chrome-devtools-mcp/issues/1767) by AgentSeal (closed): Earlier annotation report; those tools now declare readOnlyHint false.

## What we are not certain of

- The click-after-dispatch timeout follows from the puppeteer 26.3.0 code; it was not reproduced, and how often it happens is unknown.
- Server pins puppeteer 26.3.0 in package.json; the bundled copy was not compared with the tag.
- install_pwa / uninstall_pwa / resolve_devtools_comment repeat behaviour is decided by Chrome code not read.
- Protocol timeout default of 180 s is taken from a code comment in the server, not from puppeteer's source.

Is something wrong here? The proof links point to the exact lines, and we will correct it.
