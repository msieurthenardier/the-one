# Squawk 0467: GleepGlorp fill `_view` helper reads a fill before it exists

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-06
**Completed**: —

## Report
The `gleepglorp-kinds` lane failed once in the Mission 38 Flight 1 debrief's `--parallel 3`
run (loaded host): `test_flow_gleepglorp_fill_provider.py::test_a_change_across_key_taking_types_empties_the_key_and_save_stores_none`
raised `KeyError: 1`. Re-run alone it passed (4.6 s). The test helper indexes the fill list
before the fill has been recorded, a test-side race (the same class as squawk 0406), not a
product fault.

## Evidence
- `tests/browser/test_flow_gleepglorp_fill.py:542` `_view` — `return _fills(w)[fid]`, called from
  `_deliver` (`:546`).
- Debrief run: `PARALLEL_RESULT rc=1 total=3059s lanes=26 failed=gleepglorp-kinds`
  (`missions/38-chats-you-can-keep-up-with/flights/01-unread-that-lasts/flight-debrief.md`,
  Test Metrics).

## Corrective Action
*(written at completion)*

## Verification
Make `_view` (or `_deliver`) wait for fill `fid` to exist before indexing; the named test and the
`gleepglorp-kinds` lane pass, and a forced delay before the fill is recorded no longer raises.

## Sign-Off
*(written at completion)*
