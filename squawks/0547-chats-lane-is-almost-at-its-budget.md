# Squawk 0547: The chats browser lane is almost at its time budget

**Status**: completed
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-23
**Completed**: 2026-12-23

## Report
The `chats` lane took 525 of its 540 seconds in sortie 34's release gate. The next few tests added to it will put it over.

## Evidence
- `make gate-release` on the tree committed as `2fa05515`, 1-minute load 0.80 before it: `chats` 525 s. Sortie 31's release gate: 323 s, on a loaded host.
- Sub-agent tests from Mission 41 are 40 of the lane's 226 cases and 165 of its 509 s of test time.
- Budgets are in the table in `scripts/run-tests.sh`.

## Corrective Action
New lane `chats-subagents`: the glob `test_flow_chats_subagent*.py` (6 files), subtracted from `chats` (18 files now); the `chat` alias still runs them. Budgets, both PROVISIONAL: `chats` 540 -> 450 s and `chats-subagents` 240 s, worked out from sortie 34's release gate (sub-agent cases 165 s of the lane's 509 s, lane wall 525 s) with the usual 25% margin, rounded up to 30 s. No lane was measured.

Files: `scripts/run-tests.sh` (lane list, canonical lanes, budgets, help comments, glob, resolver), `tests/test_run_tests_lanes.py`, `CLAUDE.md`, `the_one/agents.md`. CI and the Makefile do not list lanes.

## Verification
The lane tests pass with the capped-run and Windows packaging tests (120 passed), and `--parallel 3 --plan` lists the new lane. The two budgets are NOT confirmed by a quiet run (operator: no timing runs for this batch).

## Sign-Off
**Reviewer**: independent Reviewer (Sonnet)
**Verdict**: confirmed
**Commit**: branch `squawk/turnaround-2026-12-23-b`
