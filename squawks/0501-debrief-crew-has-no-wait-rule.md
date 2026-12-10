# Squawk 0501: the flight-debrief crew file has no rule for waiting on a long run

**Status**: completed
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-10
**Completed**: 2026-12-10

*Renumbered from 0493 at completion. Sortie 26's debrief logged its own squawks 0493-0500 at
the same time; Mission 40 Flight 3's debrief and flight log cite this squawk as 0493.*

## Report
From the Mission 40 Flight 3 debrief. The debrief Developer ran `make gate-full` in the
background and waited with `until ! pgrep -f "make gate-full"`. That shell's own command line
holds the pattern, so the loop never ended. The gate passed at 13:27, but the report waited
about 70 minutes until the FD stopped the loop by its PID. `leg-execution.md` already forbids
`pgrep` wait loops for the Developer and the Reviewer; `flight-debrief.md`, whose Developer
runs the longest command of any crew, says nothing. Add the same rule to its Interaction
Protocol (the "Test metrics" section): run the gate in the background, wait for its completion
notification (or on a recorded PID with `kill -0`), and never `pgrep -f` a pattern.

## Evidence
- `.flightops/agent-crews/leg-execution.md:207-211`: "Do not start backgrounded `sleep N`
  timers or `pgrep` wait loops ... `pgrep -f <pattern>` also matches your own shell command".
- `.flightops/agent-crews/flight-debrief.md`, "Test metrics: reuse the flight's gate": no
  waiting rule.

## Corrective Action
Added the waiting rule to `.flightops/agent-crews/flight-debrief.md` in two places: a bullet
at the end of the Interaction Protocol's "Test metrics: reuse the flight's gate" section, and a
bullet under "Test Metrics" in the Developer: Debrief Interview prompt. Both say: run in the
background, wait for the completion notification (or `kill -0` on a launch-recorded PID), never
a `pgrep -f <pattern>` loop, and end every background task before reporting.

## Verification
`grep -n "pgrep" .flightops/agent-crews/flight-debrief.md` finds the rule in both places (the
Interaction Protocol bullet and the Developer prompt bullet). The file keeps its `## Crew`,
`## Interaction Protocol` and `## Prompts` sections, and the fenced blocks stay balanced (even
count of ``` lines). No tests run (Markdown under `.flightops/` only).

## Sign-Off
Reviewer (Haiku; no security-sensitive surface), 2026-12-10: `[HANDOFF:confirmed]`, no
blocking issues. The rule is in both places, the file's structure and fences are intact, and it
agrees with `leg-execution.md` (which lacks only the `kill -0` fallback this file adds: benign).
Committed in the `squawk: turnaround 2026-12-10` commit on `squawk/turnaround-2026-12-10`.
