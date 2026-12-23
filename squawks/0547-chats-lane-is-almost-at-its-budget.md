# Squawk 0547: The chats browser lane is almost at its time budget

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-23

## Report
The `chats` lane took 525 of its 540 seconds in sortie 34's release gate. The next few tests added to it will put it over.

## Evidence
- `make gate-release` on the tree committed as `2fa05515`, 1-minute load 0.80 before it: `chats` 525 s. Sortie 31's release gate: 323 s, on a loaded host.
- Sub-agent tests from Mission 41 are 40 of the lane's 226 cases and 165 of its 509 s of test time.
- Budgets are in the table in `scripts/run-tests.sh`.

## Corrective Action
*(written at completion)*
Suggested: move the sub-agent files to a lane of their own through a glob, as `chats-list` was, and set both budgets from that gate by the usual rule. `tests/test_run_tests_lanes.py` pins the lane partition.

## Verification
*(written at completion)*
Suggested: the lane tests pass, and the next quiet release gate confirms both budgets.
