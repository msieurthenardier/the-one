# Squawk 0505: The documented netns unit skip count is 16, observed 17

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-13

## Report
`CLAUDE.md` says the unit tier skips 16 tests under `THE_ONE_TEST_NETNS=1`. The gate's unit tier has shown 17 for at least two flights. A wrong documented figure weakens the "read `-rs` before treating another count as drift" check. Found in the sortie 28 debrief.

## Evidence
- `CLAUDE.md:149` — "is normally 12 on Linux (16 under `THE_ONE_TEST_NETNS=1`)".
- `sorties/27-start-at-sign-in/flight-debrief.md:124,131` — 14,001 passed, 17 skipped and 14,107 passed, 17 skipped, both under netns.
- `sorties/28-routines-the-agent-cannot-change/flight-log.md` (leg 1) — gate unit tier 14,141 passed, 17 skipped; plain `make test-unit` 12 skipped.

## Corrective Action
*(to fill: run the unit tier under `THE_ONE_TEST_NETNS=1` with `-rs`, name the fifth netns-only skip and confirm it is expected, then update `CLAUDE.md` (and `the_one/agents.md` if it repeats the figure) to 17 with the reason)*

## Verification
*(to fill)*
