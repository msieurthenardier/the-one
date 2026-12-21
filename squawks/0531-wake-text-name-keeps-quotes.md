# Squawk 0531: A sub-agent's name keeps its double quotes inside the quoted name in wake texts

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-21
**Completed**: —

## Report
The wake and check-in texts quote each run's name, as in `s1 "Reader A then B": finished`. `clip_name` collapses whitespace and clips the length but leaves `"` in place, so a name containing a double quote (or `": finished`) blurs where the name ends in the text the agent reads. The agent names its own runs and the wake carries no report text, so the risk is small, but the quoted form is meant to be unambiguous. Found at the Mission 41 Flight 3 debrief.

## Evidence
- `the_one/subagents/results.py:239` — `clip_name` (whitespace collapse and clip only).
- The stored wake text in the behavior run `tests/behavior/subagents-background-wake/runs/2026-12-21-14-04-12.md`, checkpoint 6.

## Corrective Action
*(written at completion)*

Suggested: in `clip_name`, replace `"` with `'` (or strip it) before clipping. This is tool-result text, not platform prompt text, so no eval run is needed; check the wake-text pins in `tests/test_subagents_wake_texts.py`.

## Verification
A test in `tests/test_subagents_wake_texts.py`: a name with `"` and `": finished` in it produces a wake text in which the name's quotes are the only double quotes around it.

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
