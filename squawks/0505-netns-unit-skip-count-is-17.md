# Squawk 0505: The documented netns unit skip count is 16, observed 17

**Status**: completed
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-13
**Completed**: 2026-12-18

## Report
`CLAUDE.md` says the unit tier skips 16 tests under `THE_ONE_TEST_NETNS=1`. The gate's unit tier has shown 17 for at least two flights. A wrong documented figure weakens the "read `-rs` before treating another count as drift" check. Found in the sortie 28 debrief.

## Evidence
- `CLAUDE.md:149` — "is normally 12 on Linux (16 under `THE_ONE_TEST_NETNS=1`)".
- `sorties/27-start-at-sign-in/flight-debrief.md:124,131` — 14,001 passed, 17 skipped and 14,107 passed, 17 skipped, both under netns.
- `sorties/28-routines-the-agent-cannot-change/flight-log.md` (leg 1) — gate unit tier 14,141 passed, 17 skipped; plain `make test-unit` 12 skipped.

## Corrective Action
Ran the unit tier under `THE_ONE_TEST_NETNS=1` with `-rs` (sortie 31, leg 3): 14,967 passed, 17 skipped. The 12 usual skips (10 `tests/test_pty_windows.py`, `tests/test_pty_dispatch.py:56`, `tests/test_time_zones.py:270`) plus five that skip because `unshare -rn` maps the user to uid 0: `tests/test_kb_walk.py:192`, `tests/test_kb_watcher.py:428`, `tests/test_packaging_apprun.py:186`, `tests/test_test_history_matching.py:517` and the fifth, `tests/test_autostart.py:509` ("the folder is writable anyway (running as root)"), a permission test that cannot hold as root. The fifth skip is expected. `CLAUDE.md` ("Expected unit skip count") and `the_one/agents.md` ("Unit skip counts") now say 17 under netns, with the five sources.

## Verification
The `-rs` log of that run lists the 17 skips above; `CLAUDE.md` and `the_one/agents.md` carry the figure 17 for `THE_ONE_TEST_NETNS=1` (12 without it). The sortie's later gates agree: each standard gate's unit tier showed 17 skipped under the network namespace, and the release gate's unit tier 14,982 passed, 17 skipped.

## Sign-Off
**Reviewer**: Reviewer agent (Haiku), the documents-and-rules scope of sortie 31's flight review; it checked the 12 and 17 counts and their sources against the test files' skip lines
**Verdict**: confirmed (the first cycle asked for a pointer from `CLAUDE.md` to the five sources in `the_one/agents.md` "Unit skip counts"; applied and re-confirmed)
**Commit**: the `sortie/31` commit on branch `sortie/31-leaner-gates-picked-by-doodlebug` (completed inside sortie 31, leg 3, not as a squawk of its own)
