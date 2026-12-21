# Squawk 0528: The unit tier's per-test timeout did not stop a test blocked on a dead database future

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-21
**Completed**: —

## Report
In Mission 41 Flight 3's final gate, one unit test hung forever and the whole tier was killed at `TEST_TIMEOUT` (1200 s), instead of that test failing at the tier's per-test `--timeout 120`. The hang was a test awaiting a leaked aiosqlite connection on a closed event loop (fixed at its cause in that flight). pytest-timeout does work in the tier (three `TestAuthAndInfo` tests timed out at 120 s in the same fix pass). The hang reproduced only with `--timeout-method=thread`, so the default signal method likely cannot interrupt a loop blocked on that future, or the teardown after it hangs again. A per-test timeout that misses this turns one stuck test into a lost 20-minute gate. Found at the Mission 41 Flight 3 debrief.

## Evidence
- `Makefile` `test-unit` recipe passes `--timeout $(UNIT_TEST_TIMEOUT)` (120); pytest-timeout 2.4.0 is installed.
- The hung test: `tests/test_ws_storage_edge_shim_visibility.py::test_resume_on_non_connector_session_does_not_tag` (before Flight 3's fix: a `record_resume` stub and the conftest guard `_no_db_singleton_outlives_its_test`).
- The flight log, "Fix pass 1: unit-tier hang", for the reproduction.

## Corrective Action
*(written at completion)*

Suggested: reproduce with a test that awaits a future on a closed loop under the tier's settings; if the signal method cannot interrupt it, set `timeout_method = thread` for the unit tier (pyproject or the Makefile recipe) and check it does not break the xdist workers. If the fix needs a choice beyond the timeout method, escalate.

## Verification
A deliberately hung test (awaiting a never-resolved future) fails at the per-test timeout under `make test-unit`, and the tier finishes.

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
