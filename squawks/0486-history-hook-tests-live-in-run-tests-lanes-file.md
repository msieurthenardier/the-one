# Squawk 0486: the history hook tests live in the 1,207-line run-tests lanes file

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-09
**Completed**: —

## Report
From the Mission 40 Flight 1 debrief. Mission 40 Flight 1 appended its 20 `run-tests.sh`
history hook tests (with `FAKE_HISTORY_PYTHON`, `_history_env`, `_history_run`, `_calls`,
`_store` and `_HISTORY_TIMEOUT`) to `tests/test_run_tests_lanes.py`, which is now 1,207 lines.
They are a separate concern (the recorder), not lane partitioning. Move them, with their
helpers, into `tests/test_test_history_hooks.py` beside the other `test_test_history_*` files,
with no change to any test body.

## Evidence
- `wc -l tests/test_run_tests_lanes.py` gives 1207.
- `tests/test_run_tests_lanes.py:909` starts `def _history_env`; the hook tests follow it to the
  end of the file.
- `tests/test_run_tests_lanes.py:26` defines `_HISTORY_TIMEOUT`.

## Corrective Action
*(written at completion)*

## Verification
- The same test count before and after across the two files (`pytest --collect-only -q`).
- Both files pass.
- `tests/test_run_tests_lanes.py` still pins the lane partition.

## Sign-Off
*(written at completion)*
