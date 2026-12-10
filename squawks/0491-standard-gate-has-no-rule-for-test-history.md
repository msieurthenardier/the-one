# Squawk 0491: the standard gate runs the full browser suite for any `scripts/test_history/` change

**Status**: completed
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-09
**Completed**: 2026-12-10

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
Mission 40 Flight 3 Leg 1 added the `test-history` rule in `scripts/test_map/rules.py`
(`Rule("test-history", ("scripts/test_history/**",), (("none",),))`): a change confined to
`scripts/test_history/**` selects no browser test. `scripts/test_map/**`, `scripts/run-tests.sh`
and `scripts/standard_gate.sh` stay in `HARNESS` (the full-suite list in `rules.py`).
Flight 3 Leg 4 then made the gate capped: a change that selects nothing and triggers no floor
now prints `standard gate: no browser tests selected` and exits 0. The rule uses the `none`
action, so the "smoke only" alternative this report allowed was not needed; the `("smoke",)`
action survives in `rules.py` as the **floor trigger** while the smoke set itself is retired.

## Verification
Done: `tests/test_test_map_select.py::test_a_test_history_only_change_runs_no_browser_test`
(a `scripts/test_history/x.py` edit selects no file, no floor trigger, not FULL) and
`::test_a_test_history_change_with_a_harness_file_is_still_full` (the same edit with
`tests/conftest.py` is FULL); the rule is also listed in the select tests' rule table.
Original plan: a selector unit test in the style of the existing ones: a change confined to
`scripts/test_history/*.py` selects no browser lanes (or smoke only), and a change that also
touches `tests/conftest.py` still selects FULL. `make gate` on the fix itself shows the new
selection line. If the rule format cannot express "unit tier only" without a design choice,
escalate rather than invent one.

## Sign-Off
- Reviewed in Mission 40 Flight 3's flight review (Reviewer, Haiku: `[HANDOFF:confirmed]`,
  2026-12-10), with the fix pass re-checked.
- Signed off by the Flight Director.
- Commit: the Flight 3 commit, `flight/3: Picking and running the hundred (Mission 40)`, on
  branch `flight/03-picking-and-running-the-hundred`.
