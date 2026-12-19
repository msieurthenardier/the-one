# Squawk 0519: A nested-runner unit test times out under host load

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-18
**Completed**: —

## Report
A unit test that runs `scripts/run-tests.sh --parallel 3` with a fake Python gives the nested run 60 seconds. On a loaded host that is not always enough, and the unit tier fails for a reason unrelated to the change. It failed the first standard gate of sortie 31's leg 3 (host load 4 to 5 from other sessions), which cost one more gate run.

## Evidence
- `tests/_runner_helpers.py::_run_parallel` — `subprocess.run([... "--parallel", "3", ...], timeout=60, ...)`, with `"TEST_TIMEOUT": "120"` in the child's environment. Every `_run_parallel` caller shares the limit.
- The failing test was `tests/test_run_tests_lanes.py::test_select_run_with_a_failing_lane_fails_the_run` (`subprocess.TimeoutExpired` at 60 s). Alone it passed in 0.84 s, and it passed in every other unit run of the sortie on the same tree (sortie 31 flight log, Anomalies).
- The unit tier runs under pytest-xdist, so several nested runners can start at once on top of whatever else loads the host.
- `tests/test_run_tests_lanes.py` has two more direct `subprocess.run(..., timeout=60)` calls of the runner (`_plan_timeout`, and the `--lane chats-list` loop near line 736).

## Corrective Action
*(written at completion)*

Suggested direction: give the nested runs a limit that survives a loaded host (one named constant in `tests/_runner_helpers.py`, well above the one second the run needs, for example 180 s, used by all three call sites). The child's own `TEST_TIMEOUT` (120 in `_run_parallel`, 60 in the `--lane` loop) is the runner's kill time for its fake lanes and can stay. Do not mark the test flaky or retry it.

## Verification
`tests/test_run_tests_lanes.py` passes, and the three call sites use the one constant. The limit is a ceiling, so no test can show the flake is gone; the check is that the limit is the named constant and that the file's run time on a quiet host is unchanged.

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
