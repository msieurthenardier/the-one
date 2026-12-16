# Squawk 0510: The docs make "harness edit" look like a FULL trigger by itself

**Status**: completed
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-15
**Completed**: 2026-12-15

## Report
`CLAUDE.md` says the standard gate's last line asks for `make gate-full` "on a FULL change (harness or dependency edits)". Sortie 29's Flight Director took a lane-list edit of `scripts/run-tests.sh` as a harness edit and treated the branch as FULL. In fact the selector exempts an edit confined to lane definitions: it selects the test files that changed lane, runs both engines, and does not go FULL. None of the branch's standard gates printed the FULL line. The cost was two partial `gate-full` runs (over an hour of host time) and an operator waiver that was not needed. The docs should say that the gate's own last line is the only trigger, and name the lane-definition exemption. Found at the sortie 29 debrief.

## Evidence
- `CLAUDE.md`, Testing, "Gates (M39, M40)" bullet — "on a FULL change (harness or dependency edits) its last line says to run `make gate-full` before merge"; the Commands block (`make gate` line) repeats "a FULL change says to run gate-full before merge".
- `the_one/agents.md`, "The floor (M40 F3 DD9 …)" bullet, "Gate tiers" sentence — "A FULL change (harness, dependency or unmapped paths) still runs a capped set and prints, last, …"; no mention of the exemption.
- `scripts/test_map/select.py::_lane_membership` and `scripts/test_map/shell_lanes.py` (module docstring) — a change whose every changed line is in the lane-definition block, the `BUDGET` table, `CANON_LANES` / `LANE_LIST`, or a comment or blank line selects by lane membership; any other changed line is FULL.
- `sorties/29-agents-see-tool-images/flight-log.md` — the correction note under "`make gate-full` on `b55a56e6` cancelled".

## Corrective Action
Reworded the trigger in docs only; no code changed. `CLAUDE.md` (Testing, "Gates (M39, M40)"): `make gate-full` before merge is required only when the standard gate's own last line asks for it (`FULL change`, or the selector-failure line); the line decides, not the diff, and a lane-definition-only edit of `scripts/run-tests.sh` is named as not FULL, pointing to agents.md for the detail (kept minimal, squawk 0397). The agents.md sentence carries the detail: a modified (not added or deleted) `run-tests.sh` whose every changed line is in the lane-definition block, `BUDGET` table, `CANON_LANES`/`LANE_LIST`, or a comment or blank line. `the_one/agents.md`: one sentence before "A FULL change (harness, dependency or unmapped paths) ..." saying the last line, not the diff, decides FULL and citing `select._lane_membership`, `shell_lanes.py` and M39 F1 L5 (both engines still asked for, since `scripts/run-tests.sh` is in `ENGINE_HARNESS`); and the "Gate tiers (M39 F1)" claim that a flight "runs full by itself when the flight touched the harness" now says the gate says to run gate-full when its last line reports a FULL change. The wording was chosen so the gate output is the single source of truth.

## Verification
`make gate` (standard, doc-only query): unit tier 14368 passed, 17 skipped (this covers every test that reads CLAUDE.md or agents.md). `capped: 0 item(s) of at most 100`, `engines: chromium`, last line `standard gate: no browser tests selected` (not FULL). No PARALLEL_RESULT line (no browser run). Log: /tmp/claude-1000/s/650100852790/scratchpad/sq0510-gate.log. The review's two wording follow-ups (name the selector-failure line; trim the CLAUDE.md addition) changed text only and were not re-gated.

## Sign-Off
**Reviewer**: Reviewer agent (Sonnet), read-only review checked against `scripts/test_map/select.py`, `shell_lanes.py`, `rules.py` and `scripts/standard_gate.sh`
**Verdict**: confirmed (two non-blocking items applied and re-confirmed: the selector-failure line named; the CLAUDE.md addition trimmed, with the detail in agents.md)
**Commit**: the `squawk/0510` commit on branch `squawk/0510-gate-full-trigger-wording`
