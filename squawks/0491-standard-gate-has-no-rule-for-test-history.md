# Squawk 0491: the standard gate runs the full browser suite for any `scripts/test_history/` change

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-09
**Completed**: —

## Report
From the Mission 40 Flight 2 debrief. No selector rule claims `scripts/test_history/**`, so
`make gate` falls through to "unmapped" and selects FULL: about 30 minutes of browser lanes. No
browser test imports these modules. `scripts/run-tests.sh` calls the recorder after the lanes
end, guarded so it cannot change their result. Flight 2's review fix pass (a doc number and an
`except` merge) paid a full 26-lane run for this reason. Flight 3 will change these modules
repeatedly.

Add a rule in `scripts/test_map/rules.py` that claims `scripts/test_history/**` with no browser
action (or `smoke` only, if the rule format needs an action). Do not claim `scripts/test_map/**`
or `scripts/run-tests.sh`; those stay in HARNESS.

## Evidence
- The Flight 2 fix-pass gate's selection line (recorded in
  `missions/40-the-hundred-that-matter/flights/02-test-catalog-and-search/flight-log.md`):
  `standard gate: FULL (unmapped path scripts/test_history/__main__.py: no rule claims it)`.
- `scripts/test_map/select.py:345`: `sel.set_full(f"unmapped path {fc.path}: no rule claims it")`.
- `scripts/test_map/rules.py` `HARNESS` lists `scripts/run-tests.sh` and `scripts/test_map/**`,
  not `scripts/test_history/**`.

## Corrective Action
*(written at completion)*

## Verification
A selector unit test in the style of the existing ones: a change confined to
`scripts/test_history/*.py` selects no browser lanes (or smoke only), and a change that also
touches `tests/conftest.py` still selects FULL. `make gate` on the fix itself shows the new
selection line. If the rule format cannot express "unit tier only" without a design choice,
escalate rather than invent one.

## Sign-Off
*(written at completion)*
