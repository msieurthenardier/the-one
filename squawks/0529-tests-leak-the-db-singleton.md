# Squawk 0529: 83 unit tests leave the process-wide database connection open

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-21
**Completed**: —

## Report
83 unit tests in 12 files leave the process-wide aiosqlite `get_connection()` singleton open when they end. A later test on another event loop that awaits it hangs (Mission 41 Flight 3's final-gate hang), and the leftover non-daemon threads kept workers from exiting ("all passed, never exited"). Flight 3 added an autouse guard that closes a leaked singleton after each test and warns with the test's id, so the leak no longer hangs anything, but the guard only warns. Found at the Mission 41 Flight 3 final gate; the guard's warnings are the worklist.

## Evidence
- `tests/conftest.py` — `_no_db_singleton_outlives_its_test` and `_close_leaked_db_singleton` (closes, sets the singleton to None, `warnings.warn` naming the test).
- Counts from the warnings: `tests/test_mcp_pool.py` 29, `test_ws_message_branch_crash_guard.py` 11, `test_db_api.py` 6, `test_cut_off_notice.py` 6, `test_chat_search_merge.py` 6, `test_chat_search_backfill.py` 5, `test_api_context_window.py` 5, and five more files.

## Corrective Action
*(written at completion)*

Suggested: close the singleton in each leaking test or its fixture (one repeated pattern; start with `test_mcp_pool.py`), then make the guard fail instead of warn so a new leak cannot land. The singleton's design (one connection bound to one loop) is out of scope here; it is a design item for the mission's routine maintenance.

## Verification
`make test-unit` shows no leak warning from the guard; with the guard set to fail, the tier passes, and a test that deliberately leaks the singleton fails.

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
