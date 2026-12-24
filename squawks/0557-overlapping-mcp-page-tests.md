# Squawk 0557: Overlapping MCP page tests

**Status**: completed
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-24
**Completed**: 2026-12-24

## Report
Sortie 36 left browser tests that seem to cover the same thing twice, and a file whose name no longer fits. They cost gate time: the gate can run only 100.

## Evidence
From the sortie's debrief, judged mostly by name. Read each pair before removing one. All under `tests/browser/`; line numbers at `d37f4781`.
- `test_flow_studio_mcp_editor_signin_lifecycle.py:156` and `test_ui_mcp_connection_line.py:338`
- `test_flow_studio_mcp_editor_status.py:521` and `:543`, and `test_ui_mcp_connection_line.py:239` and `:408`
- `test_flow_studio_mcp_editor_reconnect.py:159`, `:180` and `:197`, and `test_flow_studio_mcp_editor_create.py:368` and `test_ui_mcp_connection_line.py:172`, `:518` and `:545`
- `test_mcp_test_connection_button.py` tests no button any more: rename it or move its tests.

## Corrective Action
Each named pair was read in full. "Flow" is the real app (Chromium); "ui" is `test_ui_mcp_connection_line.py` (the component on a harness, Chromium and WebKit).

**Removed** (three tests):
- Flow status `test_a_failed_sign_in_says_so_and_leaves_reconnect_live`: its message and button are asserted by ui `test_any_other_sign_in_failure_is_an_error_in_plain_words`, on the same code path.
- Flow reconnect `test_a_click_that_needs_a_sign_in_opens_the_window`: flow `test_a_save_that_needs_a_sign_in_opens_nothing_until_reconnect` makes the same two assertions (window opened once, link focused) in the same layer, by Enter instead of a click.
- ui `test_reconnect_hands_its_focus_to_the_sign_in_block`: ui `test_after_a_save_the_line_asks_and_reconnect_opens_the_window` asserts the same focus move.

**Moved**: `to_be_enabled` on Reconnect, from the first removed test into the ui failure test (focus alone does not prove it).

**Kept**:
- Flow lifecycle closed-popup test and its ui twin: only the flow one shows the real tools list filling after a late token.
- Flow `test_reconnect_and_save_stay_live_while_a_sign_in_waits`: unsaved changes during a sign-in, with the real editor. ui `test_reconnect_starts_over_...`: a second sign-in, and the old one's cancel ignored.
- Flow save-needs-sign-in (the wiring of a save) and flow create-needs-sign-in (the create path); ui after-a-save (the component's `noAutoPopup`).
- Flow and ui unsaved-changes tests: the flow one uses real dirty tracking and Cancel; the ui one covers narrow widths and both engines.

**Renamed**: `test_mcp_test_connection_button.py` to `test_flow_studio_mcp_check_results.py` (what a check puts in the Server and Tools sections). Not `..._mcp_editor_...`, which the MCP lanes' partition test reserves. It stays in the `library` lane.

**Files**: `tests/browser/test_flow_studio_mcp_editor_status.py`, `test_flow_studio_mcp_editor_reconnect.py`, `test_ui_mcp_connection_line.py`, the renamed file, `test_flow_provider_plan_signin.py` (a docstring); `scripts/run-tests.sh`.

## Verification
The renamed file, the ui file and the flow status and reconnect files: 112 passed. `test_run_tests_lanes.py` and `test_nav_helper.py`: 147 passed; `--lane library --list` includes the renamed file and no other checked lane does.

Batch standard gate passed (unit 14952 passed, 17 skipped; 100 browser items), fingerprint `8807b94b0c1a04deab8d93bb06b21eff992bcf6d82ca213ffab0201711876476`.

## Sign-off
Code review (Sonnet): confirmed 2026-12-24, no meaningful coverage lost. Branch `squawk/turnaround-2026-12-24`.
