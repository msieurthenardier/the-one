# Squawk 0454: Re-budget the layout, connectors and three slightly-over lanes from the sortie 23 quiet reading

**Status**: completed
**Type**: servicing
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: 2026-11-29

## Report
The sortie 23 debrief's full `--parallel 3` run started on a quiet host (1-minute load 1.01; the host does not idle lower). It finished green, `rc=0 total=3379s`, with five lanes off budget:

| Lane | Wall (s) | Budget (s) | Note |
|---|---|---|---|
| layout | 611 | 240 | standing outlier, provisional since sortie 21 (599 there) |
| connectors | 150 | 300 | new lane, provisional |
| contracts-controls | 545 | 540 | over by 1% |
| providers | 430 | 420 | over by 2% |
| shared | 436 | 420 | over by 4% (424 in sortie 21) |

Re-budget `layout` and `connectors` from this reading. For the three that are over by a few percent, raise them only if a second quiet reading agrees. Record the history in `the_one/agents.md` "Browser test lanes, budgets and run policy".

## Evidence
- `scripts/run-tests.sh` — `declare -A BUDGET=(` table.
- Debrief run log: `PARALLEL_RESULT rc=0 total=3379s lanes=25 failed=-`. Summarised in `sorties/23-connectors-per-agent/flight-debrief.md`, Test metrics.
- Quiet-host rule: squawk 0259 and CLAUDE.md "Host policy".

## Corrective Action
Applied the recorded rule (`the_one/agents.md` "Browser test lanes, budgets and run policy": new budget = wall x 1.25 rounded up to 30 s, for a lane over budget or moved more than 15%) to the sortie 23 quiet reading, with no new browser run:
- `layout` 240 to 780 s (611 x 1.25 = 764, rounded up). Provisional wording dropped.
- `connectors` 300 to 210 s (150 x 1.25 = 188, rounded up). Provisional wording dropped.
- `contracts-controls` (540), `providers` (420) and `shared` (420) are unchanged. The squawk asks for a second quiet reading, and none is recorded: sortie 21's debrief run (`contracts-controls` 575, `providers` 424, `shared` 424) started at load 4.7 and says its timings are reference only; sortie 5, 17 and 18 over-budget readings were loaded too. The next quiet `--parallel 3` run settles these three (shared would become 570 at wall 436).

Edited `scripts/run-tests.sh` (BUDGET table), `the_one/agents.md` (lane description and the budget history entry).

## Verification
- `bash -n scripts/run-tests.sh`: ok.
- `PYTHON=.venv/bin/python bash scripts/run-tests.sh tests/test_run_tests_lanes.py -x --timeout 60`: 23 passed. No test pins the old layout or connectors numbers (grep of `tests/`).
- `THE_ONE_TEST_NETNS=1 make test-unit`: 12573 passed, 15 skipped (includes the doc-drift tests and `test_gleepglorp_guide.py`).
- No browser gate was run; this is a re-budget from recorded readings only.

## Sign-Off
**Reviewer**: Reviewer agent (Sonnet), one batch review of the 2026-11-29 turnaround (0449-0458). Confirmed:
- the `the_one/agents.md` convention (measured plus 25%, rounded up to 30 s) was applied correctly: layout 611 → 780, connectors 150 → 210;
- only the two `BUDGET` lines changed, with no lane membership or runner change.

`shared`, `contracts-controls` and `providers` stay as they are until a second quiet reading exists. The Flight Director's premise that sortie 21's `shared` reading was quiet was wrong: it started at load 4.7.
**Verdict**: confirmed
**Commit**: see PR (single commit on `squawk/turnaround-2026-11-29`)
