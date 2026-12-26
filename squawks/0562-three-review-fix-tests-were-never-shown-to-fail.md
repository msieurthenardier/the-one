# Squawk 0562: Three of sortie 37's review fixes have tests never shown to fail

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-25

## Report
The tests for fixes 2, 3 and 6 in sortie 37's "Review fixes" pass, but nobody checked that they fail when the fix is taken out. They may prove nothing.

## Evidence
`sorties/37-sub-agents-on-for-new-agents/flight-log.md`, "Review fixes".

## Corrective Action

## Verification
For each: take the fix out, see its test fail, put the fix back, see it pass. Correct any test that does not fail.
