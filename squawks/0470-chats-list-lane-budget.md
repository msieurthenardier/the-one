# Squawk 0470: Re-budget the `chats-list` lane from a quiet reading

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-06
**Completed**: —

## Report
The `chats-list` lane (Mission 38 Flight 1) has a provisional 300 s budget. No quiet-host
`--parallel 3` reading exists yet: the debrief's run was loaded (1-minute load 6-18), so the
quiet-host rule (squawk 0259) forbids re-budgeting from it.

## Evidence
- `scripts/run-tests.sh:71` — `[chats-list]=300   # M38 F1 L3 PROVISIONAL ...`
- Readings: Leg 3 solo 65 s, Leg 4 solo 79 s, debrief `--parallel 3` (loaded) 85 s, 13 tests
  (`missions/38-chats-you-can-keep-up-with/flights/01-unread-that-lasts/flight-debrief.md`).

## Corrective Action
*(written at completion)*

## Verification
A `--parallel 3` run with no other test process and a 1-minute load below about 1.0 records the
lane's time; the budget is set from it per the run-tests.sh rule and the history in
`the_one/agents.md` is updated. Natural moment: Flight 2's quiet gate, after it adds tests.

## Sign-Off
*(written at completion)*
