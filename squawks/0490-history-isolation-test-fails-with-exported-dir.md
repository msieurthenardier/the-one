# Squawk 0490: the history isolation test fails when `THE_ONE_TEST_HISTORY_DIR` is exported

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-09
**Completed**: —

## Report
From the Mission 40 Flight 2 debrief. With `THE_ONE_TEST_HISTORY_DIR` exported to any scratch
directory, `tests/test_test_history_catalog.py::test_the_history_store_in_a_test_process_is_not_the_real_one`
fails. `tests/conftest.py` keeps a caller's value and mints its own `the-one-pytest-history-*`
directory only when the variable is unset. The test asserts the minted name. The docs ask a
developer to export the variable for manual catalog syncs, so a developer who does so and then
runs the unit tests in the same shell sees a false failure.

Reproduce: `THE_ONE_TEST_HISTORY_DIR=$HOME/scratch-hist .venv/bin/python -m pytest
tests/test_test_history_catalog.py -k not_the_real_one -q`.

## Evidence
- `tests/test_test_history_catalog.py:777-781`: `assert "the-one-pytest-history-" in str(got)`.
- `tests/conftest.py:69`: `if "THE_ONE_TEST_HISTORY_DIR" not in os.environ:` (a caller's value
  wins).
- Reproduced by the Flight 2 debrief Developer: 1 failed with the variable exported; 348 passed
  without it.

## Corrective Action
*(written at completion)*

## Verification
The test passes with the variable unset and with it exported to a scratch directory. It still
fails if the store resolves to the real `<git common dir>/the-one-test-history/`: keep the
"not the real one" assertion and drop or condition the name check.

## Sign-Off
*(written at completion)*
