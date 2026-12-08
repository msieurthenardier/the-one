# Squawk 0478: State how a HAT leg's inline fixes are closed (owning lanes plus unit)

**Status**: completed
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-07
**Completed**: 2026-12-08

## Report

Mission 38 Flight 3's Technical Approach closed its two small HAT fixes on a full `make gate`,
about 53 minutes on a quiet host. The operator stopped it after about 19 minutes: "an hour for a
full test suite is too long". The evidence that counted was the lanes owning each touched file,
plus the unit tier, and those had already passed.

Write the rule into `.flightops/agent-crews/leg-execution.md`, in the Interaction Protocol near
Code Review:
- A HAT leg's inline fixes close on the unit tier plus every browser lane that owns a touched
  file. Choose the lanes by grep, per squawk 0334's rule.
- The full gate runs only when a touched shared file has consumers outside those lanes, and at
  the mission's end.
- The flight log records the evidence set.

## Evidence

- `missions/38-chats-you-can-keep-up-with/flights/03-alignment/flight-log.md`, "Closing gate cut
  short".
- `missions/38-chats-you-can-keep-up-with/flights/03-alignment/flight-debrief.md`, Process and
  Methodology Observation 2.
- `CLAUDE.md`, "Choose gate lanes by what asserts on a shared list (squawk 0334)".

## Corrective Action

Mission 39 Flight 1 Leg 6 replaced the "owning lanes plus unit" rule with the standard gate.
`make gate` now runs the unit tier in full, then only the browser tests the change touches plus
smoke (`scripts/standard_gate.sh`; the full suite when the selector says FULL or crashes);
`make gate-full` is the old full gate. `.flightops/agent-crews/leg-execution.md` gained a "Gate
tiers" section in the Interaction Protocol: a HAT leg's inline fixes close on the standard gate,
the flight log records its `standard gate: ...` selection line, and `make gate-full` runs only
for a mission's last flight, a release and lane budget readings. The Developer fix-pass rule and
batch mode say the same. `the_one/agents.md` "Gate tiers (M39 F1)" carries the tier list, and
CLAUDE.md's "Gates (M39)" bullet points to it.

## Verification

The crew file states the rule (`.flightops/agent-crews/leg-execution.md`, "Gate tiers"). Its
structure (`## Crew`, `## Interaction Protocol`, `## Prompts` with fenced blocks) is intact.

## Sign-Off
**Reviewer**: the Mission 39 Flight 1 Reviewer (Haiku), flight review cycles 1 and 2, which
checked that the crew file's "Gate tiers" section agrees with `the_one/agents.md`.
`[HANDOFF:confirmed]`.
**Verdict**: confirmed
**Commit**: the `flight/1: Run what the change touches (Mission 39)` commit on
`flight/01-run-what-the-change-touches`.
