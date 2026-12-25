# Playwright: what happens when an agent sends the same change twice

Code read: [microsoft/playwright](https://github.com/microsoft/playwright) at commit `d1e04e6a12` (2026-12-24). We read the code. We did not run it.

Scope: Read packages/playwright-core/src/tools/backend in microsoft/playwright (commit d1e04e6) for microsoft/playwright-mcp (commit 5c51bcf, 41427 stars). 54 entries that change something: default core tools plus those behind --caps network, storage, devtools, pdf, and page-registered webmcp_* tools. --caps vision tools are the browser_mouse_* ones. Left out: skillOnly tools (not offered over MCP), config and testing tools (read/assert only), and read tools that write a file only when an optional filename is given (snapshot, find, console, network requests, evaluate).

## The situation

The first call succeeded, the reply was lost, and the agent sends the same call again with the same input.

| Result of the second call | Tools |
|---|---|
| Stays one | 25 |
| Done twice | 17 |
| Refused | 7 |
| Depends on the input | 5 |

## The server itself

- Sends a request again by itself: No. No re-send of a performed action was found. Playwright's action loop retries the checks before dispatch (not visible, not stable, detached) until the action timeout.
- Timeout: action 5 s, navigation 60 s, expect 5 s. Defaults, changeable with --timeout-action / --timeout-navigation. evaluate, run_code, mouse, keyboard, cookie and storage calls pass none.
- Idempotency key: none. No tool takes a request id or key.

## Every tool that changes something

| Tool | Second call | Why | Hints | Look first with | Proof |
|---|---|---|---|---|---|
| `browser_drop` | Done twice | Each call dispatches a new drop event; what the page does with it is the page's business. | correct | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/files.ts#L95) |
| `browser_press_key` | Done twice | Each call is a new key press (Enter can submit again, a character is typed again). | correct | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/keyboard.ts#L44) |
| `browser_mouse_down` | Done twice | Each call sends another mouse-down input event. | correct | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/mouse.ts#L61) |
| `browser_mouse_up` | Done twice | Each call sends another mouse-up input event. | correct | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/mouse.ts#L84) |
| `browser_mouse_wheel` | Done twice | A relative scroll is applied again. | correct | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/mouse.ts#L104) |
| `browser_mouse_click_xy` | Done twice | A second click event is dispatched. | correct | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/mouse.ts#L139) |
| `browser_mouse_drag_xy` | Done twice | The whole down, move, up sequence runs again. | correct | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/mouse.ts#L172) |
| `browser_navigate_back` | Done twice | The second call goes back one more page. | correct | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/navigate.ts#L53) |
| `browser_click` | Done twice | A second click event is dispatched; a submit or buy button fires again. | correct | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/snapshot.ts#L95) |
| `browser_drag` | Done twice | The drag and drop is performed again. | correct | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/snapshot.ts#L126) |
| `browser_route` | Done twice | Each call pushes another entry for the same pattern; browser_route_list shows both. | correct | browser_route_list | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/route.ts#L156) |
| `browser_storage_state` | Done twice | Without the optional filename each call writes a new timestamped file; with a filename the same file is overwritten. | contradicts the code | - | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/storage.ts#L40) |
| `browser_pdf_save` | Done twice | Without the optional filename each call writes a new timestamped file; with a filename the same file is overwritten. | contradicts the code | - | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/pdf.ts#L40) |
| `browser_take_screenshot` | Done twice | Without the optional filename each call writes a new timestamped file; with a filename the same file is overwritten. | contradicts the code | - | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/screenshot.ts#L85) |
| `browser_resume` | Done twice | A second resume or step runs the script further, to the next pause; it does not check which pause the caller meant. | correct | - | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/devtools.ts#L74) |
| `browser_annotate` | Done twice | A second call starts another annotation client and waits for the user to draw again. | contradicts the code | - | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/devtools.ts#L144) |
| `browser_video_chapter` | Done twice | Another chapter card is shown and recorded. | contradicts the code | - | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/video.ts#L101) |
| `browser_close` | Stays one | The second call launches or reattaches and closes again; the end state is a closed browser. With a shared context both calls are refused. | safer than needed | browser_tabs | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/common.ts#L39) |
| `browser_resize` | Stays one | Sets the same width and height again. | safer than needed | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/common.ts#L58) |
| `browser_emulate_media` | Stays one | Sets the same media features again. | safer than needed | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/emulation.ts#L44) |
| `browser_fill_form` | Stays one | fill, setChecked and selectOption set a target value, so the fields end the same. | safer than needed | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/form.ts#L49) |
| `browser_mouse_move_xy` | Stays one | Moves to the same point. | safer than needed | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/mouse.ts#L38) |
| `browser_navigate` | Stays one | The tab ends on the same URL; the page is requested again. | safer than needed | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/navigate.ts#L35) |
| `browser_hover` | Stays one | Hovering again leaves the same pointer state. | safer than needed | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/snapshot.ts#L147) |
| `browser_select_option` | Stays one | Selects the same values again. | safer than needed | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/snapshot.ts#L171) |
| `browser_network_state_set` | Stays one | Sets the same state. | safer than needed | - | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/network.ts#L293) |
| `browser_unroute` | Stays one | The second call reports 'Removed 0 route(s)' as success. | safer than needed | browser_route_list | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/route.ts#L228) |
| `browser_cookie_set` | Stays one | The same name, domain and path is overwritten. | safer than needed | browser_cookie_get | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/cookies.ts#L127) |
| `browser_cookie_delete` | Stays one | Nothing left to delete; reports success. | safer than needed | browser_cookie_list | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/cookies.ts#L150) |
| `browser_cookie_clear` | Stays one | Already empty. | safer than needed | browser_cookie_list | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/cookies.ts#L169) |
| `browser_set_storage_state` | Stays one | Restores the same file again; anything the page stored between the calls is wiped a second time. | safer than needed | browser_cookie_list | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/storage.ts#L60) |
| `browser_localstorage_set` | Stays one | setItem with the same key and value. | safer than needed | browser_localstorage_get | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/webstorage.ts#L82) |
| `browser_localstorage_delete` | Stays one | Removing a missing key succeeds. | safer than needed | browser_localstorage_get | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/webstorage.ts#L101) |
| `browser_localstorage_clear` | Stays one | Already empty. | safer than needed | browser_localstorage_list | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/webstorage.ts#L118) |
| `browser_sessionstorage_set` | Stays one | setItem with the same key and value. | safer than needed | browser_sessionstorage_get | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/webstorage.ts#L186) |
| `browser_sessionstorage_delete` | Stays one | Removing a missing key succeeds. | safer than needed | browser_sessionstorage_get | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/webstorage.ts#L205) |
| `browser_sessionstorage_clear` | Stays one | Already empty. | safer than needed | browser_sessionstorage_list | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/webstorage.ts#L222) |
| `browser_highlight` | Stays one | The same element is highlighted again. | contradicts the code | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/devtools.ts#L94) |
| `browser_hide_highlight` | Stays one | Nothing left to hide. | contradicts the code | - | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/devtools.ts#L117) |
| `browser_stop_video` | Stays one | The second call answers 'No videos were recorded.' as success; the file names of the first call are not repeated. | contradicts the code | - | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/video.ts#L69) |
| `browser_video_show_actions` | Stays one | Same setting applied again. | contradicts the code | - | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/video.ts#L135) |
| `browser_video_hide_actions` | Stays one | Already off. | contradicts the code | - | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/video.ts#L159) |
| `browser_handle_dialog` | Refused | The first call clears the dialog state; the second is refused because no modal state is present. If the page has opened another dialog meanwhile, the second call answers that one. | correct | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/dialogs.ts#L39) |
| `browser_file_upload` | Refused | The first call clears the file-chooser state; the second is refused unless the page opened a new chooser. | correct | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/files.ts#L47) |
| `browser_start_recording` | Refused | 'Recording is already in progress.' | contradicts the code | - | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/recorder.ts#L34) |
| `browser_stop_recording` | Refused | The recording is gone, so the second call throws; the recorded actions of the first call are lost with the reply. | contradicts the code | - | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/recorder.ts#L53) |
| `browser_start_tracing` | Refused | 'Tracing has already been started.' | contradicts the code | - | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/tracing.ts#L36) |
| `browser_stop_tracing` | Refused | 'Tracing is not started'; the file links of the first call are lost with the reply. | contradicts the code | - | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/tracing.ts#L56) |
| `browser_start_video` | Refused | 'Video recording has already been started.' | contradicts the code | - | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/video.ts#L46) |
| `browser_evaluate` | Depends on the input | Arbitrary JavaScript: a read or an assignment is one, a click(), POST fetch or append is two. | correct | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/evaluate.ts#L59) |
| `browser_run_code_unsafe` | Depends on the input | Arbitrary Playwright code in the server process; the effect follows the code. | correct | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/runCode.ts#L81) |
| `browser_type` | Depends on the input | Default (fill) replaces the text: one. slowly=true uses pressSequentially, which types again at the cursor: two. submit=true presses Enter again: two. | correct | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/keyboard.ts#L103) |
| `browser_tabs` | Depends on the input | new: two (another tab). select: one. list: no change. close: by index or current tab, not by id, so a second close hits the tab that moved into that index (done twice) or fails with 'Tab N not found'. | correct | browser_tabs | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/tabs.ts#L55) |
| `webmcp_<page tool name>` | Depends on the input | The server passes the arguments to the page's own tool; the page decides what a second call does. | correct | browser_snapshot | [code](https://github.com/microsoft/playwright/blob/d1e04e6a123802949452704adbae8126e7f86165/packages/playwright-core/src/tools/backend/webmcp.ts#L217) |

## A fix

- When a click times out, say whether the click was already sent; today only the call log shows it.
- Tools that write a file or record are marked read-only. Issue #1828 in playwright-mcp reported wrong annotations first.

## Already reported by others

- [Tool schemas: defaulted params advertised as `required`, read-only/destructive annotations are inaccurate, and negative numbers are accepted](https://github.com/microsoft/playwright-mcp/issues/1828) by CloneOfAlex (closed): Already reported that readOnlyHint/destructiveHint are wrong (screenshot, snapshot and others); a maintainer closed it as 'Low impact'.
- [browser_click on a checkbox snapshot ref times out when its associated label receives the click](https://github.com/microsoft/playwright-mcp/issues/1916) by mxschmitt (closed): A click timeout case where the check is before dispatch; maintainer: works as intended.

## What we are not certain of

- The playwright-mcp package pins playwright-core 1.67.0-alpha-2026-12-21; the code read is main of 24 Dec, not that exact alpha.
- Whether readOnly-typed tools count as 'changing' is a judgment: highlight, video overlays and recorder change only the debugging state.
- mouse_down/up repeated: that the browser delivers a second event was not proven from browser code.
- A browser dialog opening during an action interrupts the handler; the page-level state then decides what a repeat does.

Is something wrong here? The proof links point to the exact lines, and we will correct it.
