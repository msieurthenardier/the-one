# Squawk 0503: A scratch history store goes on the browser half only

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-11
**Completed**: —

## Report
A scratch `THE_ONE_TEST_HISTORY_DIR` (used to keep a gate's history records away from the real
store) belongs on the browser half of the standard gate only: `scripts/standard_gate.sh`.
Exported to a whole `make gate`, it reaches the unit tier, which fails its isolation test by
design. Nothing documents this.

The Flight Director hit it at Mission 40 Flight 4, Leg 3 (the flight debrief's Recommendation 5).

## Evidence
- `tests/test_test_history_catalog.py::test_the_history_store_in_a_test_process_is_not_the_real_one`:
  `assert "the-one-pytest-history-" in str(got)` failed with `got` =
  `<scratchpad>/hist3`, under
  `THE_ONE_TEST_HISTORY_DIR=<scratch> GATE_SELECT_ARGS=... make gate QUERY=...`. The run was
  1 failed, 13,932 passed.
- `the_one/agents.md` "Test history (M40 F1)" documents `THE_ONE_TEST_HISTORY_DIR` as a redirect,
  and nothing about the unit tier refusing it.
- The working pattern: `THE_ONE_TEST_NETNS=1 THE_ONE_TEST_HISTORY_DIR=<scratch>
  PYTHON=.venv/bin/python THE_ONE_TEST_ENGINES=chromium GATE_SELECT_ARGS=... QUERY=... bash
  scripts/standard_gate.sh` (Flight 4, Legs 2b and 3).

## Corrective Action
*(written at completion)*

## Verification

## Sign-Off
*(written at completion)*
**Reviewer**:
**Verdict**:
**Commit**:
