# Squawk 0462: Behavior spec wording fixes from the sortie 24 fake-platforms run

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: —

## Report
The sortie 24 run of `tests/behavior/connectors-per-agent-fake-platforms.md` passed 25/25. Its Validator recommended wording changes so the spec matches the built UI and captures its evidence reliably:
- Steps 5, 14, 17, 19, 27 and 28: ask for a short screenshot burst after Save. The "Agent saved" toast appears about 0.5 s after Save.
- Step 27: the "answered in" line appears right after Take over, before Save. Say so.
- Steps 27 and 28: expect "`@<handle>` · answered in …". Inject the handle with `author_username` (squawk 0461), so the expected text can read "@otherbot".
- Steps 19 and 21: scroll to Channels before the screenshot.
- Steps 28 and 29: keep "poll after each inject, with timestamps". The fake records replies only, so the one-to-one count rests on timing and log order.
- Step 30: expect a bare id in mono, after squawk 0460, or else reword the clause to "the id alone, no second line".

Spec wording only: no product or fake change in this squawk. Complete it after, or in the same turnaround as, 0460 and 0461.

## Evidence
- `tests/behavior/connectors-per-agent-fake-platforms/runs/2026-11-29-19-51-42.md` — Orchestrator Notes, "Spec wording the Validator suggests", and Validator closing, "Recommended spec changes".
- `sorties/24-add-bots-by-id/flight-debrief.md` — Action Items, squawk candidates.

Verify: a read-through of the edited steps against the fakes (no Witnessed re-run needed for wording), and `tests/test_behavior_specs*` if a spec-shape test exists.

## Corrective Action

## Verification

## Sign-Off
