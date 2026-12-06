# Leg: search-route

**Status**: completed
**Flight**: [Search and filter the Chats list](../flight.md)

## Objective

Make the index complete and reachable: a startup sweep that erases orphan index rows, a
background backfill that indexes every chat the index does not yet hold, and `GET
/api/chat/search`, with the one-second target and `mark_read` measured on 1,000 chats.

## Context

- Flight DD1 (the route and its shape), DD5 (the startup sweep), DD6 (the backfill), DD7 (the
  query rules, already in `_chat_search.search` from Leg 1), DD8 (timings), DD12 (modules and
  sizes).
- Leg 1 landed (uncommitted on `flight/02-search-and-filter`):
  `the_one/db/_chat_search.py` (473 lines) with `ensure_index` (called at the end of
  `ensure_schema` on every start, so this leg does not call it), `extract`, `index_chat`,
  `forget_chats`, `search(conn, query) -> SearchResult(available, results)`,
  `normalize_query` (raises `ValueError` over 200 characters), `index_available(conn)`,
  per-connection on/off state with `reset_state`. Saves indexed at about 2 ms (append) and 38
  ms (full re-index of a 28 KB chat) on a production-pragma connection. Every delete path
  erases (falsified). See the flight log's Leg 1 entry.
- After an upgrade every existing chat has no `chat_search_docs` row, so it is not searchable
  until the backfill reaches it (or its next save indexes it).
- `search` takes the highest matching rowid per chat, then reads each hit's text with one query
  per hit to build its snippet; with up to 5,000 hits that loop is the likely tail. This leg
  batches it and measures the result.

## Inputs

- `the_one/db/_chat_search.py` (Leg 1), `the_one/db/_write_lock.py::write_transaction`.
- `the_one/interfaces/web/chat_read_api.py` — the router pattern: no prefix, a call-time
  `_api` lookup of `api.get_connection` (no import cycle), attached at the bottom of `api.py`
  (around lines 5025-5029).
- `the_one/interfaces/web/app.py` lifespan: background tasks started after
  `start_periodic_sweep()` (around line 361: the web-session reaper, `_chat_history_purge_loop`,
  the model-catalog loop) and stopped at shutdown (around line 691 and the purge task's stop
  near line 1761). `app.py` is 4057 lines at its 4057 ceiling.
- `the_one/mcp/oauth/_state.py::start_periodic_sweep` / `stop_periodic_sweep` — the idempotent
  start, cancel-and-await stop helper pattern.
- `the_one/interfaces/web/api.py` — 5029 of 5040.
- `the_one/db/_read_state.py::mark_read` (Flight 1).
- `tests/test_chat_search_erasure.py` (Leg 1) — the per-path erasure tests.
- `tests/_api_app.py::shared_app()` for API-client tests; `tests/_credential_helpers.py::
  auth_headers()`.
- The planning probe's generator, for the shape of realistic data:
  `/tmp/claude-1000/s/356977847928/scratchpad/f2-search-probe/build.py` (scratch, may be gone;
  the flight log records its distribution).

## Outputs

- `the_one/db/_chat_search.py` (Leg 1's module, 473 lines, room to grow) gains
  `sweep_orphans(conn)`, which runs inside the caller's transaction (this module never opens
  one): collect the `doc_id`s whose `session_id` is not in `chat_sessions`; for each, the
  existing `_delete_range` (FTS range first, so `secure-delete` erases the text), then delete
  those docs rows; then, only when `index_available(conn)`, delete FTS rows whose `rowid >> 20`
  has no docs row (a full scan of the FTS table: acceptable because it runs in the background
  task, never before serving). With the index off it still deletes orphan docs rows and never
  touches `chat_search_fts`. No `optimize`. The per-hit snippet read in `search` is batched in
  the same change: one `SELECT rowid, text FROM chat_search_fts WHERE rowid IN (…)` per chunk of
  at most 500 rowids, instead of one query per hit.
- `the_one/db/_chat_search_backfill.py` (new; the task module, in `db/` beside
  `_read_state.py`; logging through `logging.getLogger(__name__)`):
  - `backfill(conn)` — indexes chats with no docs row, newest first, in batches capped by
    extracted text bytes (about 2 MB a batch; a chat larger than the cap is a batch of its
    own). Candidates are read by keyset: `SELECT s.id, s.updated_at FROM chat_sessions s LEFT
    JOIN chat_search_docs d ON d.session_id = s.id WHERE d.doc_id IS NULL AND (s.updated_at,
    s.id) < (?, ?) ORDER BY s.updated_at DESC, s.id DESC LIMIT ?`, starting above the newest
    chat and advancing past the last row seen, so chats with no indexable text (which never get
    a docs row, Leg 1's rule) are passed once per run and never stall it; the run ends when a
    page is empty. For each candidate, read `updated_at, length(messages), messages` outside the
    lock (`async with conn.execute(…)`, cursor fully consumed); extract in a worker thread
    (`asyncio.to_thread(_chat_search.extract, messages)`: pure Python on a string, never the
    connection); then, in one `write_transaction` per batch, re-check each chat (still exists,
    same `updated_at` and `length(messages)`, still no docs row) and call `index_chat` for those
    that pass. `await asyncio.sleep(0)` after each chat read and each batch. Stops when the index
    is off.
  - `start_backfill()` / `stop_backfill()` — the `start_periodic_sweep` pattern.
    `start_backfill` is idempotent, sets `indexing` true synchronously when the index is
    available (so the first route call after startup never sees `indexing:false` over an
    incomplete index), and creates one task that gets the connection with `get_connection()` and
    runs, in separate `try` blocks, `sweep_orphans` (in its own `write_transaction`) and then
    `backfill`: a failure in the sweep is logged and the backfill still runs; a failure in the
    backfill is logged. `indexing` is set false in a `finally` on every exit (done, cancelled,
    error, index off). `stop_backfill` cancels and awaits the task and clears all module state
    (task, `indexing`). Nothing is raised into the lifespan.
  - `indexing()` — the module flag above; false when the index is off.
  - `clear_for_test()` — clears the module state without awaiting (the `_session_changes`
    pattern), called from `tests/conftest.py::reset_lifespan_singletons` so no task or
    `indexing` value leaks between tests.
  - No `THE_ONE_*` seam and no disable switch: the many existing real-lifespan tests run on
    empty or small databases, where the task finishes at once, and the conftest reset clears
    what is left.
- `the_one/interfaces/web/app.py` — `start_backfill()` right after the model-catalog loop's
  start (around line 372; after `init_db`), and `await stop_backfill()` early at shutdown beside
  the purge and catalog drains (around lines 645-655), before the pool and PTY drains and
  `close_connection` (a cancel mid-batch rolls back: `write_transaction` rolls back on
  `BaseException`). Each guarded like its neighbours. Measure the added lines and raise the
  `ALLOWANCE` ceiling by exactly that number against the working-tree file (Leg 1 already
  edited `tests/test_python_module_size.py`), with a one-line reason naming Mission 38 Flight 2.
- `the_one/interfaces/web/chat_search_api.py` (new): `GET /chat/search?q=<text>` → `{"available":
  bool, "indexing": bool, "results": [{"id": str, "snippet": str}]}`. `q` is a plain `str =
  ""` with no FastAPI `max_length` (FastAPI's own 422 echoes the input). A missing or blank `q`
  returns no results (200). A `q` over 200 characters (checked on its length before
  `normalize_query` runs any regex, then by `normalize_query` after trimming) is a hand-built
  422 in `chat_read_api._bad`'s shape (`detail=[{"type", "loc": ["query", "q"], "msg"}]`) with a
  fixed message naming the limit and never the submitted text. `indexing` is a boolean (no
  count). Attached in `api.py` beside `chat_read_api` (3 lines, within its headroom). Behind
  the credential gate like every route.
- `tests/test_chat_search_erasure.py` — each delete-path test also asserts the route returns no
  result for the chat's word.
- `tests/test_chat_search_backfill.py` and `tests/test_chat_search_api.py` (new; index tests
  carry `requires_chat_search`).
- `scripts/chat_search_timing.py` (new, developer tool, not imported by `the_one/`): builds
  1,000 realistic chats (the planning probe's distribution: 4-40 messages typical, a tail of
  long chats up to a few thousand messages and a few MB, about 30% of turns with tool output)
  through the real codec and repository in a scratch data directory it creates under a path
  passed on the command line, on a connection opened with `get_connection`'s pragmas. It is
  self-contained (the planning probe's scratch generator may be gone) and refuses the default
  data directory, any path inside it or containing it, and any data directory named in the
  environment, reusing `scripts/ui_capture.py`'s `check_capture_safety` / `_inside_or_equal` /
  `collect_env_data_dirs` and the `default_data_dir()` it uses rather than new logic. A small
  test pins the refusals (`tests/test_chat_search_timing_script.py`). It reports: backfill time for the 1,000 chats; `search` p50 and p95 over the
  planning query set (common words, rare words, 3-character prefixes, phrases, an accented
  word); the route's p95 through an in-process app client; the save cost (append and full) on
  a typical chat; `mark_read` for 1,000 unread chats (time, and the write lock's hold time).
- `the_one/agents.md` — the route, its shape, `available` and `indexing`, the backfill and the
  sweep, added to Leg 1's "Chat search index (M38 F2)" section.

## Acceptance Criteria

- [ ] **Sweep.** A database holding an orphan docs row (its chat deleted by raw SQL) and orphan
  FTS rows (a rowid range with no docs row) has neither after `sweep_orphans`, and the orphan's
  word is gone from `fts5vocab` instance rows and `chat_search_fts_content`; other chats' rows
  and their search results are untouched. With the index off, `sweep_orphans` removes orphan
  docs rows and does not raise.
- [ ] **Backfill.** On a database whose chats have no docs rows (as after the upgrade),
  `backfill` indexes every chat with indexable text; afterwards `search` finds a word from the
  oldest and the newest chat, and every chat with indexable text has a docs row. Chats are
  indexed newest first.
- [ ] **No-text chats never stall the run.** With more no-text chats than the page size, all
  newer than one indexable chat, the run still indexes the indexable chat and then ends.
- [ ] **Backfill races.** A chat deleted between the read and the batch's transaction is not
  indexed (no docs row, no FTS rows). A chat saved in that window (its `updated_at` changed;
  saves write `updated_at` with `now_iso()`, sub-second ISO, so the `updated_at` plus
  `length(messages)` re-check is sufficient) is skipped by the backfill and holds exactly the
  index its save wrote; a chat that gains text after the run passed it is indexed by that save.
  A batch never exceeds the byte cap except for a single chat larger than the cap.
- [ ] **Backfill and the event loop.** Extraction runs off the event loop (asserted, for
  example, by checking it runs in a thread other than the loop's).
- [ ] **Index off.** With the index off (`ensure_index` found it unusable or SQLite is not
  capable), the task does not index, `indexing()` is false, and the route answers
  `{"available": false, "indexing": false, "results": []}`.
- [ ] **Task lifecycle.** `start_backfill` twice starts one task; `indexing()` is true
  immediately after `start_backfill` on an available index and false after the task ends, is
  cancelled by `stop_backfill`, or raises (an exception injected into `backfill` is logged and
  does not propagate); an exception injected into the sweep still lets the backfill run.
  `stop_backfill` mid-batch leaves no partial batch (rolled back) and `indexing()` false.
- [ ] **Lifespan.** One new test drives the real `lifespan(app)` (the
  `tests/test_name_repair.py::test_lifespan_repairs_before_serving` pattern, with
  `_isolated_data_dir` and `reset_lifespan_singletons`) on a data directory holding unindexed
  chats: during the lifespan the task runs and the chats become searchable; on exit the task is
  stopped and `indexing()` is false. If it builds its own `FastAPI`, it is added to
  `tests/test_api_app_guard.py`'s allowlist. Every existing real-lifespan test still passes.
- [ ] **Route.** `GET /api/chat/search?q=…` with the credential returns the shape above;
  results equal `search`'s, in order, as `{"id", "snippet"}` objects; `indexing` reflects the
  backfill; a blank `q` returns 200 with no results; a 201-character `q` and a 1 MB `q` are each
  a 422 at `["query", "q"]` whose body does not contain the submitted text; without the
  credential it is a 401 (`tests/test_credential_gate.py` gates a new GET by default).
- [ ] **Route on every delete path.** Each erasure test in `tests/test_chat_search_erasure.py`
  also asserts the route returns nothing for the deleted chat's word.
- [ ] **Timing, in the unit tier.** A unit test builds 1,000 chats of modest size (a few MB of
  text in total) on a template database and asserts `search` p95 under 300 ms over the query
  set, warm. It runs in under 10 s on this host; if it cannot, it moves to the timing script
  and the leg says so.
- [ ] **Timing, at full scale.** `scripts/chat_search_timing.py` runs once on this host and its
  numbers are recorded in the flight log: backfill time, `search` and route p50/p95 (target
  route p95 under 300 ms), save costs, and `mark_read` for 1,000 chats. If the route's p95 is
  over 300 ms, the snippet loop is batched (one query for all hit rowids) and re-measured. The
  host's 1-minute load at the time of the run is recorded with the numbers. (The snippet read
  is batched up front, per Outputs; this criterion re-checks it.)
- [ ] **Gates.** `THE_ONE_TEST_NETNS=1 make test-unit` passes with the usual skip count; ruff
  check and format clean on the four trees; the module-size test passes (`app.py` raised with
  its reason; `api.py` within 5040; every new module under 800 lines).
- [ ] **Docs.** The agents.md section covers the route, the sweep and the backfill as shipped.

## Verification Steps

- `PYTHON=.venv/bin/python bash scripts/run-tests.sh tests/test_chat_search_backfill.py
  tests/test_chat_search_api.py tests/test_chat_search_erasure.py tests/test_chat_search_index.py
  -x --timeout 120`
- `THE_ONE_TEST_NETNS=1 make test-unit` (report pass, fail and skip counts; `-rs` for any new
  skip).
- `.venv/bin/python scripts/chat_search_timing.py --dir /tmp/claude-1000/s/356977847928/scratchpad/chat-search-timing`
  (with `uptime` recorded alongside).
- `ruff check the_one/ tests/ scripts/ evals/`; `ruff format --check the_one/ tests/ scripts/ evals/`.
- `.venv/bin/python -m pytest tests/test_python_module_size.py -q`.

## Implementation Guidance

1. **Sweep** in `_chat_search.py`, as in Outputs: orphan docs ids first, `_delete_range` for
   each, docs delete, then (index available only) `DELETE FROM chat_search_fts WHERE rowid IN
   (SELECT rowid FROM chat_search_fts WHERE (rowid >> 20) NOT IN (SELECT doc_id FROM
   chat_search_docs))`. With `secure-delete` on, the text is erased as it goes. The task calls
   it inside its own `write_transaction` (a new module may call `write_transaction`;
   `tests/test_db_write_lock.py` forbids only `.commit()` / `.rollback()` outside `_write_lock.py`
   and `schema.py`). Batch the snippet read in `search` in the same change.
2. **Backfill loop** by keyset, as in Outputs (no tried-set needed: the keyset moves past
   no-text chats). A no-text chat is passed again at each restart, which is cheap.
3. **`indexing`** as in Outputs: set true synchronously in `start_backfill`, false in the
   task's `finally`, cleared by `stop_backfill` and `clear_for_test`. One process, one task.
4. **Lifespan calls.** Placement as in Outputs; import inside the lifespan like its neighbours.
   Add `clear_for_test()` to `tests/conftest.py::reset_lifespan_singletons` beside the
   `_session_changes` and `_viewing` clears.
5. **Route.** Follow `chat_read_api.py`: `router = APIRouter()`, the `_api` call-time lookup for
   `get_connection`, `@router.get("/chat/search")`, a `q: str = ""` query parameter; map
   `ValueError` from `normalize_query` to `HTTPException(422, detail=[{"loc": ["query", "q"],
   "msg": …, "type": "value_error"}])` in the project's 422 style (check how `chat_read_api`
   shapes its 422 and match it).
6. **Timing script.** Write it in `scripts/` with a `--dir` argument; build data with a seeded
   `random.Random` so runs are comparable; never touch port 8484, 8485 or the default data
   directory (the `ui_capture.py` safety helpers, per Outputs). It must not start a server; the
   route is measured with the in-process app client against the scratch directory (set
   `THE_ONE_DATA_DIR` for the process before importing the app).
7. **Unit timing test.** Build its database with `tests/_schema_template.py`
   (`connect_template_db` / `copy_template`), never `ensure_schema(` or `init_db(` directly.
   Keep it deterministic and small enough for the unit tier; measure with `time.perf_counter`
   over warm repeats; assert p95, not the mean. Mark index tests `requires_chat_search` (they
   skip on the CI image's SQLite 3.40.1 until squawk 0472).

## Edge Cases

- **A huge chat** (MBs of text): a batch of its own; extraction in a thread.
- **A chat with no indexable text**: never gets a docs row; passed once per run by the keyset.
- **Many real-lifespan tests** now start the task: on their empty or small databases it ends at
  once; `stop_backfill` at shutdown and the conftest clear keep it from leaking.
- **The connection closing under the task** (shutdown ordering): `stop_backfill` runs before
  `close_connection`; an error from a closed connection inside the task is logged, not raised.
- **Shutdown mid-batch**: the cancel rolls back the batch's transaction (`write_transaction`
  rolls back on `BaseException`); the next start resumes.
- **The index turned off mid-run**: the run ends; `indexing()` false; the route says
  `available: false`.
- **A query that matches thousands of chats** (a common word): capped at 5,000 by `search`;
  measured in the timing script.
- **Unknown `q` characters** (`"`, `*`, `NEAR`, `:`): literal, as Leg 1 tested.

## Design Review

Developer (Sonnet), 2026-12-06: approve with changes. Applied: the lifespan criterion moved to
the real `lifespan(app)` (the shared app never runs it) with a conftest clear for the task's
state; the task's lifecycle pinned (`indexing` true synchronously at start, false in `finally`,
sweep and backfill in separate `try` blocks, no test seam); keyset paging instead of a tried-set
(a tried-set over a `LIMIT` page could end the run early); the 422 hand-built without echoing
`q`; the sweep moved into `_chat_search.py` to reuse `_delete_range`, safe with the index off;
the snippet read batched up front; the timing script reuses `ui_capture.py`'s safety helpers;
stop placement before the drains. Answers: a sweep failure does not stop the backfill;
`updated_at` is written by `now_iso()` (sub-second), so the `updated_at` plus length re-check
stands; `indexing` stays a boolean (flight DD1); one new lifespan test.

## Citation Audit

Checked against the working tree on `flight/02-search-and-filter` after Leg 1 (2026-12-06):
`_chat_search.py` public functions and `SearchResult`, `_SEARCH_SQL` and the per-hit snippet
query (lines 384-473); `ensure_index` (162-187); `chat_read_api.py` router, `_api` lookup and
`mark_chats_read` (lines 14-76); `api.py` attachment block (5025-5029), 5029 lines;
`app.py` lifespan start block (around 352-368), `stop_periodic_sweep` at shutdown (around 691),
the purge task's stop (around 1761), 4057 lines; `mcp/oauth/_state.py::start_periodic_sweep`
and `stop_periodic_sweep` (around 192-230); `tests/test_python_module_size.py` ceilings for
`api.py` (5040) and `app.py` (4057). All present as cited.
