# Squawk 0492: `aliases.canonical` falls back to identity silently at its step cap

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-09
**Completed**: —

## Report
From the Mission 40 Flight 2 debrief. When one `canonical` walk exceeds `MAX_STEPS`
(200,000), it returns the input id unchanged, so a test silently loses the history its aliases
would have given it. Real alias graphs are tiny and the cap should never trip, but a fallback
that changes which history a test inherits should be visible when it does. Count the
fallbacks in the index (or the call) and surface the count as one `note:` line on stderr from
the readers that already print notes (`report`, `cases`, `catalog`, `search`).

## Evidence
- `scripts/test_history/aliases.py:22`: `MAX_STEPS = 200_000  # a safety cap on one walk ...`.
- `scripts/test_history/aliases.py:103`: `if steps > MAX_STEPS:` returns without any record.

## Corrective Action
*(written at completion)*

## Verification
A unit test with a lowered cap (monkeypatched `MAX_STEPS`) on a small cyclic or dense alias
graph: the walk returns identity as before, and the count is 1 and appears as a note. With no
fallback, output is unchanged (the existing `tests/test_test_history_aliases.py` pins).

## Sign-Off
*(written at completion)*
