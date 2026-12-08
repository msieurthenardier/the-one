# Squawk 0481: Fills list may serve a stale WAL snapshot from the shared connection

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-08
**Completed**: —

## Report
Found while completing squawk 0467 (Mission 39 Flight 3 Leg 1). A browser test committed a
fill row with a sync `sqlite3` insert, then `GET /api/gleepglorp/fills?session_id=...` did not
list it (`KeyError: 1`) once, under a loaded `--parallel 3` run. Re-run alone it passed. The
"read before the fill exists" reading does not match the code: the row was committed first.
A suspected product-side cause, not reproduced: the route reads through the server's single
shared aiosqlite connection, and a read on that connection inside an open implicit transaction
(another task's DML, not yet committed, on the same connection) sees the snapshot taken when
that transaction began, which can predate the test's out-of-process commit.

## Evidence
- `tests/browser/seeders.py::seed_gleepglorp_fill` — `sqlite3.connect(...)`, `INSERT`,
  `conn.commit()`, then `conn.close()` before the test reads.
- `the_one/interfaces/web/gleepglorp_fills_api.py::list_gleepglorp_fills` — `get_connection()`
  then `GleepGlorpFillRepository(conn).list_for_session(session_id)`.
- `the_one/db/connection.py::get_connection` — one process-wide `aiosqlite` connection, WAL mode.
- `the_one/gleepglorp/status_rows.py::list_for_session_rows` — a plain `SELECT ... ORDER BY id`;
  it takes no lock and starts no transaction of its own, so it reads within whatever
  transaction the shared connection has open.
- Related: squawk 0467 (the test-side wait added), `the_one/db/_write_lock.py::write_transaction`.

## Corrective Action
*(written at completion)* First confirm the cause (a probe holding a write transaction open on
the shared connection while an out-of-process commit lands, then a list read). If confirmed,
read list endpoints outside a write transaction's snapshot or commit before the read.

## Verification
A unit test that opens a write transaction on the shared connection, commits a row from a
second connection, and expects the list route to return it.

## Sign-Off
*(written at completion)*
