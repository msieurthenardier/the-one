# Squawk 0488: the flight-debrief crew file's metrics rule does not ask for the engine

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-09
**Completed**: —

## Report
From the Mission 40 Flight 1 debrief. Since Mission 39 Flight 4, `make test-browser` and
`make gate` run Chromium only, while earlier debriefs and the lane budgets are both-engine
numbers.

The crew file's "Test metrics: reuse the flight's gate" rule says to name which run each
number came from, but not the engine. So a Chromium-only fresh debrief run can read as a large
speed-up against a both-engine prior. The M40 F1 debrief named the engine by hand: Chromium
1,633 s against both-engine 2,074 s.

Add one line: every timing names its engines (`engines=` from `PARALLEL_RESULT`), and timings
are compared only like for like.

## Evidence
- `.flightops/agent-crews/flight-debrief.md:77`: "- **Either way,** say which run each number
  came from."
- The Makefile's browser recipes default `THE_ONE_TEST_ENGINES` to `chromium` (CLAUDE.md
  "Engines (M39 F4)").

## Corrective Action
*(written at completion)*

## Verification
Read-through. This is project configuration, not a plugin file; `/mission-control:init-project`
must not be run to "fix" it.

## Sign-Off
*(written at completion)*
