# Squawk 0485: agents.md "Test history" leaves three rules unstated

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-09
**Completed**: —

## Report
From the Mission 40 Flight 1 debrief. `the_one/agents.md` "Test history (M40 F1)" does not
state three rules that the flight settled, so the next reader must find them in the flight log:
- **Resolution rule:** a test that passed in a lane's junit closes earlier failures, whatever
  the lane's status (`killed`, `unknown`). Lane status gates only "full runs passed" (DD6).
  This was accepted by the operator at review cycle 3.
- **What records:** `make test-unit` does not record. Only top-level `run-tests.sh --parallel`
  and `--lane` runs record.
- **Staggered timeouts:** a test that spawns `run-tests.sh` sets its limits so that the
  runner's own `TEST_TIMEOUT` fires first, then the subprocess timeout, then pytest's. Equal
  limits gave no margin and no diagnostics.

## Evidence
- `the_one/agents.md:3770`: "## Test history (M40 F1)".
- `missions/40-the-hundred-that-matter/flights/01-failure-history/flight-log.md` "Decisions"
  (the resolution rule).
- `scripts/test_history/record.py:record`: `passed.add(nid)` for every junit pass, with no
  lane-status gate.
- `tests/test_run_tests_lanes.py:26`: `_HISTORY_TIMEOUT = pytest.mark.timeout(240)`, with
  runner 60 s and subprocess 120 s in `_history_env` / `_history_run`.

## Corrective Action
*(written at completion)*

## Verification
`tests/test_gleepglorp_guide.py` is unaffected (developer doc only). Read-through of the
section, and `ruff`/unit tier unchanged.

## Sign-Off
*(written at completion)*
