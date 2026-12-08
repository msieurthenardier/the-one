# Squawk 0467: GleepGlorp fill `_view` helper reads a fill before it exists

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-06
**Completed**: 2026-12-08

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

- Mission 39 Flight 3 design review: "read before the fill exists" does not match the code.
  The test seeds the fill with a committed sync `sqlite3` insert
  (`tests/browser/seeders.py::seed_gleepglorp_fill`: `INSERT`, `commit()`, `close()`) before
  `_view` runs (`test_flow_gleepglorp_fill_provider.py` around :231-238, `_fill` then
  `_deliver`). The row exists when the GET runs.
- Suspected cause, unconfirmed: the GET
  (`the_one/interfaces/web/gleepglorp_fills_api.py::list_gleepglorp_fills`) reads through the
  server's one shared aiosqlite connection in WAL mode (`the_one/db/connection.py::get_connection`)
  with a plain `SELECT` (`the_one/gleepglorp/status_rows.py::list_for_session_rows`). A read
  inside an implicit transaction another task has open on that connection sees the snapshot
  from when that transaction began, which can predate the test's out-of-process commit. That
  is a product-side cause; logged as squawk 0481. This flight makes no product change.

## Corrective Action
`_view` (`tests/browser/test_flow_gleepglorp_fill.py`) now polls `_fills(w)` every 0.1 s until
`fid` is present, for at most 5 s. On timeout it raises an `AssertionError` naming the fill id,
the session id and the ids it did see. `_fills` is unchanged. A bounded wait absorbs a stale
read whatever its cause, test-side or product-side, without hiding a fill that never arrives.

## Verification
Run 2026-12-08 (`THE_ONE_TEST_NETNS=1`, one lane after the other, quiet host):
- `run-tests.sh --lane gleepglorp-fill`: 45 passed.
- `run-tests.sh --lane gleepglorp-kinds`: 102 passed (includes the named provider test).
- The wait is a bounded poll, so a late-visible fill is absorbed and a missing one fails with
  the fill id, session and ids seen. The race itself was not reproduced (it was a single
  loaded-host occurrence), so there is no forced-delay run.

## Sign-Off
**Reviewer**: the Mission 39 Flight 3 flight-end Reviewer (Sonnet), independent of the
Developer.
**Verdict**: `[HANDOFF:confirmed]`: the bounded wait raises naming the fill and the ids seen.
**Commit**: the `flight/3: Cheaper startup (Mission 39)` commit on `flight/03-cheaper-startup`.
