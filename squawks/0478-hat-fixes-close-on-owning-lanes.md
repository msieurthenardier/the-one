# Squawk 0478: State how a HAT leg's inline fixes are closed (owning lanes plus unit)

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-07
**Completed**: —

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
*(written at completion)*

## Verification

The crew file states the rule. A crew-file structure check, if any (`## Crew`, `## Interaction
Protocol`, `## Prompts` with fenced blocks), still passes.

## Sign-Off
*(written at completion)*
