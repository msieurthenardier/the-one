# Squawk 0493: the flight-debrief crew file has no rule for waiting on a long run

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-10
**Completed**: —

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
*(written at completion)*

## Verification
`grep -n "pgrep" .flightops/agent-crews/flight-debrief.md` finds the rule; the file keeps its
`## Crew`, `## Interaction Protocol` and `## Prompts` sections with fenced prompts.

## Sign-Off
*(written at completion)*
