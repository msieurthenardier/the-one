# Squawk 0521: The debrief's test-metrics rule still asks for a fresh full run

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-18
**Completed**: —

## Report
Sortie 31 made `make gate-release` the only full-suite run and limited it to release tags and lane budget readings. The debrief crew file's test-metrics rule was only partly updated. It still tells the Flight Director to "run fresh" when the flight's gate ran on a loaded host, and describes a fresh run as the unit tier followed by a browser run. After sortie 31 a flight's gate is normally the standard gate (a capped set), so the rule either asks for a full run the project no longer makes at a debrief, or says nothing about which browser run it means. Found by the sortie 31 debrief (its Architect interview and the Flight Director's own reading).

## Evidence
- `.flightops/agent-crews/flight-debrief.md` "Test metrics: reuse the flight's gate":
  - "**Run fresh** otherwise, including when the gate ran on a loaded host or the branch was rebased onto a moved `main`. A fresh run is the unit tier first. Then check `uptime` and wait until the 1-minute load is below about 1.0 before starting the browser run."
  - In the same section: "A flight with no release gate reports lane budgets and full-suite metrics as "not measured this flight": the release gate is the only full run."
- `CLAUDE.md` "Gates": "`make gate-release` (both engines) runs before a release tag only".
- The rule also never says that a standard gate's browser counts are the capped set's, not the suite's.
- What the last three debriefs did (sortie 30, Mission 41 Flight 1, sortie 31): reuse the gate's counts, record a loaded run's times as reference only, and run the unit tier fresh.

## Corrective Action
*(written at completion)*

Suggested direction, in that one section of the crew file (and the matching lines of its "Developer: Debrief Interview" prompt if they repeat it):
- A loaded gate: reuse its counts and record its times as reference only. No fresh browser run.
- A fresh run at a debrief is the unit tier only, on a quiet host, when code changed after the gate or a clean unit timing is wanted.
- A standard gate's browser numbers are reported as the capped set's (how many tests, which engines), never as full-suite metrics.
- Full-suite metrics and lane budgets come only from a `make gate-release` on a quiet host.

## Verification
The section has no sentence that sends a debrief to a browser run. `grep -n "browser run" .flightops/agent-crews/flight-debrief.md` finds none that starts one, and the crew file still has its `## Crew`, `## Interaction Protocol` and `## Prompts` sections with fenced prompts (no file under `tests/` names this crew file, so check by reading).

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
