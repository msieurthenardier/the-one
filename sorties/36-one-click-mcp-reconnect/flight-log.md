# Flight Log: One-click MCP reconnect

**Sortie**: [flight.md](flight.md)

## Summary
All three legs are completed. The operator passed the HAT after one change: the Sign in buttons went, and a cancelled sign-in is no longer an error. Three gates passed. Debriefed: [flight-debrief.md](flight-debrief.md).

---

## Leg Progress

### library-and-connect
**Status**: landed (2026-12-23)
**Design check**: no high-severity finding; the smaller ones are under Decisions.
**Changed**: the app runs on `mcp` 2.4.0 and stores who issued a sign-in (DD1, DD2). Every connection check starts fresh and writes only while the server's row is still the one it connected with (DD4, DD5). A changed address drops the sign-in, and a sign-in or renewal that finishes after a changed address or a sign-out stores nothing (DD7).

**Files**:
- New: `the_one/mcp/oauth/sign_ins.py` (the sign-in number), `the_one/interfaces/web/mcp_connection_check.py` (the guarded writes and the one place that stores a check's answer), `tests/test_mcp_fresh_check_and_late_sign_ins.py`
- App: `the_one/mcp/{_era,_negotiate,_pool,_signin_record,client,errors,service}.py`, `the_one/mcp/oauth/{__init__,_state,errors,provider,provider_factory,storage}.py`, `the_one/interfaces/web/{api,mcp_connection_api,mcp_connection_flow}.py`, `the_one/db/{repositories,encryption_corpora}.py`, `the_one/gleepglorp/kinds/mcp_server.py`
- Packages: `pyproject.toml`, `uv.lock`, `packaging/windows/the-one.spec` (a comment)
- Docs: `the_one/agents.md`, `the_one/mcp/README.md`, `SECURITY-MODEL.md`
- Tests changed: `tests/fixtures/oauth/__init__.py`, `tests/test_gleepglorp_kind_mcp.py`, `tests/test_gleepglorp_proposals_guard.py`, `tests/test_mcp_client.py`, `tests/test_mcp_connection_reset.py`, `tests/test_mcp_failure_matrix.py`, `tests/test_mcp_last_check.py`, `tests/test_mcp_library_test_missing_values.py`, `tests/test_mcp_oauth_chat_sign_in_completion.py`, `tests/test_mcp_oauth_stored_token_refresh.py`, `tests/test_mcp_service.py`, `tests/test_mcp_signin_detection.py`, `tests/test_mcp_test_connection_negotiation.py`, `tests/test_mcp_test_connection_stale_tokens.py`, `tests/test_oauth_storage.py`, `tests/test_oauth_test_connection_endpoint.py`, `tests/test_python_module_size.py` (`db/repositories.py` 4127 to 4133), `tests/test_self_configuration_write.py`, `tests/test_streamable_http_transport.py`
- Records: `.doodlebug/results/`
- Artifacts: this log, the leg file

**Verified** (new tests are in `test_mcp_fresh_check_and_late_sign_ins.py` unless named):
- Lock: only `mcp` and `mcp-types` change version. `uv lock` also re-spelled some environment markers (see Deviations). The installed set of `.venv` moved by the same two packages.
- Renewal: a sign-in made through the real route and expired renews on a fresh provider with `interactive=False`; the expired token never reaches the server. Without the two new fields: `MCPAuthRequired`.
- Token set: `test_set_tokens_leaves_nothing_of_the_earlier_set`.
- Lost session: `test_a_real_lost_session_404_is_recognised` (a plain 404, and two with the server's own JSON error).
- Changed address, command or arguments: `test_a_new_address_never_receives_the_old_sign_in` (no `_cache` on the row; read from the headers the new server recorded), `test_mcp_service.py`, `test_mcp_last_check.py`.
- Late sign-in and late renewal, each against a changed address and a sign-out; the server holds its answer to `POST /token` until the save is done.
- Fresh check, kept lists, slow server, rejected key (`POST /register` never called), superseded answers, sign-out against a save, refused self-configuration rows: one test each or more.
- Schemas: `test_no_schema_carries_a_generated_title`.
- `WARN_URL`: `test_gleepglorp_kind_mcp.py`.

**Runs**:
- `make test-unit`, once: 14936 passed, 2 failed, 17 skipped in 272 s. Both failures were `test_build_request_headers_filters_oauth_managed_keys` for the two new keys: the test had no sample value for them. Samples added; the file then passed (10). The whole tier passed at the end of leg 2.
- Browser: lane `mcp` 105 passed; lane `mcp-connection` 101 passed, 1 error; six chat sign-in and MCP tools files 94 passed. The error is under Anomalies; its file then passed alone (18).
- **Chromium only.** The run asked for both engines, but these files use the app page, which has no WebKit variant.

**Falsified** (by editing the fix out, then back in; each named test failed):
- Storage writes without its comparison: both late sign-in and both late renewal cases, and the storage's own test.
- Address change keeps the sign-in: the new-address test and the two `moved` late cases.
- Pending sign-ins not ended: both cases of `test_a_sign_in_still_waiting_for_the_user_is_ended`.
- The check's comparison always true: both cases of `test_a_check_of_older_settings_writes_and_clears_nothing`, the sign-out and delete test, `test_a_change_just_before_the_sign_in_starts_none`.
- The comparison before the sign-in removed: `test_a_change_just_before_the_sign_in_starts_none`.
- The access token not compared: `test_a_newer_sign_in_is_not_cleared_by_a_check_of_the_old_one`.
- Every failure clears the sign-in: `test_a_server_that_does_not_answer_keeps_its_sign_in`.
- Stored posture not used as evidence: `test_a_rejected_key_starts_no_registration`.
- Closing and forgetting removed from the start: `test_a_check_closes_connections_and_forgets_the_protocol_before_it_asks`.
- Sign-out that writes back a row read earlier: `test_sign_out_keeps_a_save_that_lands_while_it_runs`.
- The bound fields not stored, or the old token set kept: the renewal test, the storage tests.
- Lost session matched by its text: the case with another text, and the three tests with the new type.
- Falsified in leg 2: the 422 for self-configuration rows, the kept and dropped tool lists.
- Not falsified: the title pin, `WARN_URL`.

**DD3, the schema difference** (2.3.0 against 2.4.0, the whole self-configuration surface dumped with each):
- Removed from the four tools' input schemas: `title` at the top (`get_my_configurationArguments`, `describe_my_capabilitiesArguments`, `update_my_descriptionArguments`, `update_my_system_promptArguments`) and, in the two update tools, on the parameters (`text`: `Text`, `apply`: `Apply`).
- Removed from the four output schemas: `title` (`..._DictOutput`).
- Results: JSON text is compact (`describe_my_capabilities` 7874 to 7264 characters, `get_my_configuration` 243 to 202), same content. An argument error no longer repeats the input value (`[type=missing]` instead of `[type=missing, input_value={...}, input_type=dict]`).
- Names, descriptions, required fields and everything else: identical.

### one-reconnect-button
**Status**: landed (2026-12-23)
**Design check**: no high-severity finding; the smaller ones are under Decisions.
**Changed**: Reconnect, Sign in and Sign out are on the status line; Test, Forget tools list and Reset connection are gone (DD6, DD8). Every save, every create and every approved change on a clean page connects by itself (DD6). `test/connect` takes no body. A passing outage of the sign-in server keeps the sign-in. The Library list shows the MCP logo (DD9).

**Files**:
- New: `tests/browser/test_flow_studio_mcp_editor_reconnect.py` (lane `mcp-connection`), `tests/browser/test_ui_mcp_connection_line.py` (lane `contracts-controls`, both engines)
- Server: `the_one/mcp/oauth/provider.py`, `the_one/mcp/client.py`, `the_one/interfaces/web/{mcp_connection_api,mcp_connection_flow,mcp_connection_check,mcp_agent_test}.py`; comments in `api.py`, `mcp_sources_api.py`, `the_one/mcp/_pool.py`
- Page: `js/areas/studio/mcp-{connection-status,server-editor,glue,editor-follow,editor-fill,editor-lifecycle,editor-shared,oauth-consent,server-info}.js`, `library-pane.js`, `js/{icons,mcp-error}.js`, `js/ui/editor.js` (`setTestState` had no other user), `css/{studio,components}.css`
- Docs: app guide `mcp-servers.md`, `the_one/agents.md`, `the_one/mcp/README.md`, test id registry, control inventory, `tests/HAT.md`, `tests/behavior/gleepglorp-fill-mcp-from-link.md`
- Tools: `scripts/run-tests.sh` (lane list), `scripts/ui_capture.py` (new surfaces `mcp-edit-failed-dirty`, `mcp-edit-signed-in`, `mcp-edit-sign-out-armed`)
- Tests: the MCP editor files, `_mcp_editor.py`, `test_mcp_test_connection_button.py`, `test_studio_mcps_tab.py`, the two Library files, `test_ui_editor_contract.py`, the two GleepGlorp MCP files, and the unit files that sent a body or named a removed id

**Runs**:
- `make test-unit`, once, at the end: 14941 passed, 17 skipped in 229 s. This also settles leg 1's two failures.
- Browser, final code: lane `mcp` 104 passed; lane `mcp-connection` 117 passed (281 s on a busy host; budget 390 s); nine more files 233 passed (174 Chromium, 59 WebKit).
- An earlier run of the lanes `mcp`, `mcp-connection` and `library` had four failures, all in the tests: two stubs answered a check but not the refetch after it, one sent a click to a disabled button, one read a wrong name. The other files of the `library` lane were not run again.

**Falsified** (by editing the fix out, then back in; each named test failed):
- An older run is not told apart: all eight cases of `test_a_save_during_a_check_starts_over_and_the_old_answer_does_nothing`.
- A start does not end an open sign-in: `test_a_save_during_a_sign_in_ends_its_wait_and_starts_over`.
- The Sign in button does not hand its focus on: the sign-in tests of both new files (Chromium and WebKit).
- Unsaved changes do not hold Reconnect: `test_unsaved_changes_...` in both new files (Chromium and WebKit).
- The line is written on every render: `test_connecting_is_announced_once_and_disturbs_nothing`.
- A reopened page is not told: `test_a_check_that_ends_after_the_page_was_reopened_still_shows`.
- An approved change always, or never, reconnects: the "unsaved edits" or the "clean" case of the follow test.
- A connect on the route's own task: both cases of `test_a_stopped_server_is_an_error_answer_not_a_500`.
- `renewal_interrupted` ignored: all four outage cases.
- From leg 1: the 422 for self-configuration rows; per-agent lists dropped on a failure, and kept on a success.
- Falsified in the fix pass: Sign out's landing focus.
- Not falsified: the superseded answer, the ignored body.

---

## Review and gates

The findings of the code review and the accessibility review, as the Flight Director passed them on in one list, and what was done:

1. **Blocking: a check request that itself fails (a 500, no network) was not announced, and the line went back to an earlier state, possibly "Connected"** (WCAG 4.1.3). The reason is now an alert on this path only; other failures are still announced once, by the line. The line misled sighted users too, so it now says "Couldn't connect" (with "last connected" when known) until the next start or a sign-out. The words are the approved ones; nothing is stored, so the Library list keeps the last recorded state.
2. **A dead sign-in could be kept for ever** (`renewal_interrupted`). An outage now counts only for a sign-in with a refresh token, and a failing discovery address only while no other one worked. This is a little stricter than asked: without a refresh token a discovery that found nothing does not count either, because there is nothing to renew. On the fake server the first resource address always answers 500 and the next one works. (The library stops at the first 5xx of the sign-in server's own metadata, so the shape cannot occur there.)
3. **Focus fell to the page when the sign-in window opened by itself.** Reconnect hands it to the sign-in block, as the Sign in button does.
4. **A disabled Reconnect was not in the tab order, so its note was hard to find.** The app's `aria-disabled` pattern is used: the button keeps its focus and tab stop, and a click does nothing. After Sign out with unsaved edits the focus is therefore on Reconnect, not on the title. Forced colours show it as disabled.
5. **Stale words** changed in `mcps-tab.js`, `WARN_DOWNLOAD`, `mcp_connection_api.py` and `mcp_connection_flow.py`. The search also found a log message in `agent/_source_index.py` and comments in `_tool_provider.py`, `_pool.py`, `provider_factory.py`, `client.py` and the MCP README. "Library Test" and "Test connection" stay in comments as the route's name.
6. **Sign out's landing focus** is falsified.

Not in this pass, logged as squawks: 0553 (the agent Test's unguarded cache write), 0554 (the sign-in block: the used consent address and the repeated "Waiting for sign-in…").

**Falsified** (each named test failed without its fix):
- The line keeps the stored state, and the reason is not an alert: `test_a_check_request_that_fails_is_announced_and_never_reads_connected` (both engines, each fix on its own).
- No refresh token needed, and a working address does not count: `test_a_sign_in_that_cannot_be_renewed_is_not_kept_for_ever` (one case, then all three with both fixes out).
- No focus handover: `test_reconnect_hands_its_focus_to_the_sign_in_block` (both engines) and `test_a_click_that_needs_a_sign_in_opens_the_window`.
- The held button acts: `test_a_held_reconnect_keeps_its_tab_stop_and_does_nothing` (both engines).
- Sign out leaves the focus alone: `test_sign_out_leaves_not_connected_with_focus_on_reconnect`, `test_sign_out_keeps_unsaved_edits`.

**Runs before the second gate**: lane `mcp-connection` 117 passed, lane `mcp` 104, four more browser files 61, the MCP, OAuth and guard unit files 1646.

**First gate** (after leg 2): passed. Unit 14941 passed, 17 skipped; browser 100 passed; load before it 5.70. Tree fingerprint before: `1ce834136432fd15a7dcf418671cd42f040f6c331ea01960792b0477a36134ea` and after (from the gate runner's report).
- `standard gate: capped: 100 item(s) of at most 100 (floor 38, edited 20, ranked 42)`
- `standard gate: left out: edited 57 function(s) over the 20 limit, ranked 235 file(s) not reached of 268`
- `standard gate: engines: chromium,webkit (engine harness changed: pyproject.toml, scripts/run-tests.sh, uv.lock)`
- `standard gate: query: The MCP server page has one Reconnect button and a Sign out on its connection status line and reconnects after every save; stored sign-ins, connection checks and the mcp 2.4 client changed, so a check, a sign-in, the tools list or the Library list could break.`
- `standard gate: ranked: doodlebug 0.7.0 (fused), 268 files ranked, 8 without vectors`
- `standard gate: ran 100 browser test item(s) (floor 38, edited 20, ranked 42); nothing more to run`

**Second gate** (after this pass): passed. Unit 14944 passed, 17 skipped; browser 100 passed; load before it 3.66. Tree fingerprint before and after: `99dae0440862b757e89d0454f44d33a657fac988ec96bf181d2206c3f7b73d48`.
- `standard gate: capped: 100 item(s) of at most 100 (floor 38, edited 20, ranked 42)`
- `standard gate: left out: edited 58 function(s) over the 20 limit, ranked 236 file(s) not reached of 268`
- `standard gate: engines: chromium,webkit (engine harness changed: pyproject.toml, scripts/run-tests.sh, uv.lock)`
- `standard gate: query: When a connection check request fails on the MCP server page the error is announced and the status line does not mislead, focus moves to the sign-in block when the sign-in window opens, and an expired sign-in that cannot be renewed asks for a new sign-in.`
- `standard gate: ranked: doodlebug 0.7.0 (fused), 268 files ranked, 4 without vectors`
- `standard gate: ran 100 browser test item(s) (floor 38, edited 20, ranked 42); nothing more to run`

---

## HAT

### Feedback 1: cancelling a sign-in
The operator cancelled on the consent page and saw "Sign-in needed [Reconnect]" with a red "✗ Sign-in failed: access_denied. [Sign in]" below. "not signing in on oauth is a weird experience when you cancel. we dont need that sign in button, reconnect covers it." And: "be sure to ask the developer to remove the dead code, not just the button."

**Changed** (page only, no Python):
- Both Sign in buttons are gone. Reconnect is the only control that starts a sign-in, always with a fresh address. After a save the line says "Sign-in needed" and no window opens.
- A cancel shows "Sign-in was cancelled." in neutral text, announced once. The line stays "Sign-in needed" and the focus goes to Reconnect.
- **A closed sign-in window ends the same way after about 2 s.** Before, the page waited 2 minutes with Reconnect held. Some sign-in pages make the window look closed while it is open, so it counts only while this page has the focus, and never after a reported success. The page then looks for a late token every 2 s, up to the server's 10 minutes, and connects if one comes.
- Other failures: "The sign-in didn't work. Choose Reconnect to try again.", with the code under Technical details. Expired or 2 minutes without a token: "The sign-in wasn't finished in time. ...". A late token is accepted after the 2 minutes too.
- "Sign-in needed" is no longer written between "Connecting…" and "Connected" after a first sign-in.
- Squawk 0554, both halves: no retry with a used address, and "Waiting for sign-in…" is written once.

**Removed with the buttons**: the test ids `mcp-sign-in-btn` and `mcp-consent-btn`, the stored consent address and its click handler, the retry area and relaunch, the focus handovers, three class names nothing styled, their registry rows and test code.

**Kept**: `noAutoPopup` (a check without a click must not open a window), `settle` and `rerun` (how a sign-in ends), `App.ui.consentLink` (also the chat and the provider page). The chat has its own sign-in code (`areas/chat/sign-in.js`) and the agent Tools tab its own message; neither used the changed module.

**Checked against real pages** on a scratch instance: cancel, closed window, a sign-in page that cuts the tie to its window, and Chromium with its popup blocker on. The window opens when the server answers within 4 s; at 6 s Chromium blocks it, the link stays, and the sign-in works through it. Not checked in a real browser: the focus rule, because the test browser always reports focus.

**Falsified** in a copy of the tree (each named test failed in both engines): the cancel, the closed window, the late token, the focus rule, the reported success, a window that is closed at once, the stale "Sign-in needed", the repeated text, the focus handover.

**Limits**
- Some services answer `access_denied` for a refusal by policy, not a cancel. The page says "cancelled" then too; since pass 2 the service's explanation is under Technical details.
- The desktop app signs in through the system browser, so the page has no window to watch and gets no message. Pass 1 missed this: after a cancel there, Reconnect was held for 2 minutes. Pass 2 frees Reconnect and shows the cancel. Still unknown there: a browser tab that was only closed (the page waits its 2 minutes, with Reconnect usable), and the service's explanation, which only the browser tab shows.

### Pass 2: the desktop app, and the reviewers' points
The operator passed the rest of the checklist ("all good other than" the cancelled sign-in). **Python changed**: a running copy needs a restart for the desktop cancel; until then its page behaves as before that change.

**Changed**
- **Reconnect is held only while a check or a save runs, or the form has unsaved changes**, no longer while a sign-in waits. A click ends the wait and starts over with a fresh address, in the browser too. The session bookkeeping that held it is removed (`sessionActive`, `endSession`, `onSessionChange`, `isDone`).
- **A cancel in the system browser reaches the page.** `test/connect` answers a `sign_in_id` (a digest of the sign-in's state), the callback remembers it in memory on `access_denied`, and the server record the page already polls returns it as `cancelled_sign_in_id`. No new route, nothing in the database. The cancel of an older sign-in is ignored.
- A refusal's `error_description` is shown under Technical details, as text, at most 500 characters; no box without one. The same limit applies to other sign-in failures.
- A token that arrives late no longer moves the focus.

**Tests**: the desktop case without a window (starting over, the cancel, an older sign-in's cancel), the refusal's reason, the late focus, and the late watch stopping on Reconnect, Sign out, leaving the page and a late cancel; on the server, which sign-in the record names.

**Falsified** in a copy of the tree, both engines: each of those four stops, Reconnect held again, the poll's cancel ignored, not matched to its sign-in, without the guard for a missing id, or ended by the first poll, the late focus, the length limit, the reason as markup, the empty box.

**Checked on a scratch instance** with the real server and no window handle: Reconnect twice gives two addresses, a cancel of the first is ignored, a cancel of the second shows within 1 s, and the next sign-in connects. Not checked in the desktop app itself.

**Seen**: `test_a_failed_reconnect_keeps_the_tools_and_survives_reopen` failed once because it ran across midnight (its "last connected" then has a date). It passed when run again; not changed.

**Runs**: the connection line file 62 passed (both engines); the editor, Library list, Tools tab and GleepGlorp MCP browser files 206 passed and the one midnight failure; MCP, OAuth and guard unit files 1503 passed.

**Gate after both HAT passes**: passed. Unit 14946 passed, 17 skipped; browser 100 passed; load before it 5.02. Tree fingerprint before and after: `3aecaef7500629b563b0656d757a0d043f01f44a15c2355aa2bbacc430898743`.
- `standard gate: warning: cap: skipped 2 item(s) of ranked (ranked:32): 1 slot(s) left`
- `standard gate: capped: 100 item(s) of at most 100 (floor 38, edited 20, ranked 42)`
- `standard gate: left out: edited 51 function(s) over the 20 limit, ranked 236 file(s) not reached of 268`
- `standard gate: engines: chromium,webkit (engine harness changed: pyproject.toml, scripts/run-tests.sh, uv.lock)`
- `standard gate: query: On the MCP server page the Sign in buttons are gone and Reconnect is the only way to start a sign-in; a cancelled or closed sign-in window shows a plain message, Reconnect stays usable while a sign-in waits, and a sign-in that finishes late still connects.`
- `standard gate: ranked: doodlebug 0.7.0 (fused), 268 files ranked, 5 without vectors`
- `standard gate: ran 100 browser test item(s) (floor 38, edited 20, ranked 42); nothing more to run`

---

## Decisions

- **The access token is compared too when a refused sign-in is cleared.** DD5 leaves the sign-in out of the comparison, so an outdated check could still clear a newer sign-in on an unchanged row. In that case the check answers with an error and keeps the sign-in.
- **The sign-in number is part of the comparison**, so a sign-out during a check supersedes it.
- **Pending sign-ins are ended** by a sign-out or a changed address. Otherwise the sign-in window would say "successful" for a sign-in that is then refused.
- **`bound_issuer` and `bound_client_id` are public values** for GleepGlorp's secret guard. Without that, a proposal that names the issuer's address would be refused as containing a stored secret.
- **A test of an unsaved address** neither carried the stored sign-in nor started a new one. Gone in leg 2, with the request body.
- **A probe that fails on a server known to be open** goes on to the connect, whose error names the reason. Otherwise the error would be less clear than today ("connection probe failed").
- **A changed server drops the whole `_cache`**, not a list of keys.
- Leg 2: **the hook for a passing outage is `TheOneOAuthClientProvider`**. The library has none: it clears its tokens and asks for a sign-in whatever stopped the renewal. The provider watches the renewal's answer and the client turns a passing reason into a connection error.
- Leg 2: **the Sign in button on the line has its own test id** (`mcp-sign-in-btn`). `mcp-consent-btn` stays the retry in the sign-in block, so no id is on the page twice. (Both removed in the HAT.)
- Leg 2: **a page reopened during a check reads the record again** when the check ends. Without it the new page would keep showing the old state.
- Leg 2: **`MCPClient.record_era` stays.** The leg's "`record_era` is gone" is about the route, which no longer decides it from a body; the check still records the protocol itself (DD5).

---

## Deviations

- **Browser files ran in Chromium only** (the leg asks for both engines); see Runs.
- **`uv.lock` has more changed lines than two packages.** `mcp` 2.4 has dependency markers for Python 3.15, so `uv` re-spelled the resolution markers and those of `cffi`, `pycparser`, `clr-loader`, `packaging` and the `pyobjc` packages. No other version moved.
- **Leg 2, a rule broken for a moment**: a throwaway test was copied into `tests/browser/` with `cp`, not the Write tool. It was deleted at once; nothing of it is left.
- **Leg 2, the flows against the real app run in Chromium only**, as in leg 1. The line, the Sign in button and the disabled note run in both engines on the disk harness.

---

## Anomalies

- **One browser setup error**: `test_destroy_is_idempotent[chromium]`, "Response has been disposed", raised in the test file's own `handle_get` route handler (`route.fetch()` then `resp.json()`). It looks like a handler outliving its page; not reproduced in one repeat, cause not proven. In leg 2 that handler no longer calls `route.fetch()`, so the error cannot come from there again.
- **A rejected key with no stored posture still costs one refused `POST /register`** (first check, or the first after a changed address). It gives the credentials error and opens no window. This is today's path (c); DD4 decides only from a stored posture. Cosmetic.
- **A temporary failure of the sign-in server during a renewal** also ends in `MCPAuthRequired`, so a check then cleared the sign-in. The library does not tell the two apart. Handled in leg 2 (`renewal_interrupted`).
- **The protocol memory's "second time in a row" count starts over with every check**, because a check forgets first. A local program that never answers the probe costs one more patient connect after each check. Cosmetic.
- **Leg 2: `test/connect` answered 500 for a stopped server** with a stored "no sign-in" posture or a missing per-agent value. The library leaves a cancelled scope on the task that ran the failed connect, and that was the route's own. The connect now has its own task. The same code was there before the sortie; not checked whether 2.3.0 failed too.
- **Leg 2: the sign-in block's retry uses the same consent address again** after a failed or expired sign-in. Reconnect gives a fresh one. As before the sortie; not fixed.
- **Leg 2: a server that registered the app but never got a token has no Sign out.** Reconnect or a changed address is the way on. Cosmetic.
- **Leg 2: a failed connect can log "Task exception was never retrieved"** (the library's own generator, closed late by the interpreter). Seen in test logs; log noise only.
- **Leg 2: `scripts/ui_capture.py` sometimes misses a page** (1 load in 60 measured): Chromium's `ERR_NETWORK_CHANGED` on script files, the known WSL fault. The tool does not run network isolated. Not fixed.

---

## Session Notes

### Flight Director Notes
- 2026-12-24: Charter agreed by the operator. The first draft covered only the library update and kept old sign-ins; the operator added the page changes and dropped the need to keep sign-ins. One sortie: with that gone, the library update has no open decisions left.
- 2026-12-24: Spike of `mcp` 2.4.0 in a scratch worktree (removed): 4 unit failures, all explained; no other package has to move. Results are in the flight's Citation Audit.
- 2026-12-24: Architect review: approve with changes (3 high, 6 medium, 1 low). All are in the flight. The high ones: a late token write could undo DD7; an outdated check could clear a new sign-in; a slow server would sign the user out on a save. No second review: no decision was replaced.
- 2026-12-24: Risk tiers: both legs high (stored sign-ins; page state with overlapping requests). Each Developer reviewed its leg before building.
- 2026-12-24: The Developer ran on Opus, not the crew file's Sonnet: the Flight Director's choice for the sign-in storage and the overlapping checks. The reviewers and the first gate ran on Sonnet.
- 2026-12-24: The passing outage of a sign-in server was moved from leg 1's anomalies into leg 2: a check on every save would have made it sign the user out more often.
- 2026-12-24: Review round 2, cause: the accessibility review blocked on a failed check request that was not announced. Older faults went to squawks 0553 and 0554.
- 2026-12-24: Both reviewers confirmed the fixes. Accepted as they are: a failed check request is heard twice (the line, then the reason); a sign-in server that answers 403 or 404 during an outage still clears the sign-in; the second gate's query did not name the held Reconnect button or Sign out's focus (both have their own tests, run in that pass).
- 2026-12-24: HAT. Cancel passed on the first fix. The operator accepted closing the sign-in window as it is ("a little awkward, but I dont know how to make it better right now"). They had not seen pass 2, which keeps Reconnect usable during the wait.
- 2026-12-24: The operator's "we dont need that sign in button, reconnect covers it" was about the button in the sign-in block. The Flight Director applied it to the one on the status line too, and told the operator.
- 2026-12-24: The desktop app itself was not tried: its case (no window handle) was tested with a stub and on a scratch server.
- 2026-12-24: The midnight failure is squawk 0555.
- 2026-12-24: The code reviewer confirmed pass 2. Left as they are, so the tree stays the one the gate tested: a deleted server's last cancelled sign-in id stays in memory until the app restarts; a comment at `tests/browser/test_flow_studio_mcp_editor_reconnect.py:188` may still say that Reconnect is held during a sign-in (fix it with 0555).
- 2026-12-24: Found while planning: a changed server address keeps the old server's access token and sends it to the new address (DD7).
