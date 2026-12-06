# Leg: erasure-cost

**Status**: completed
**Flight**: [Search and filter the Chats list](../flight.md)

> Added mid-flight (2026-12-06) after Leg 2's timing; it runs before Leg 3's implementation.
> Numbered by creation order: 04 is reserved for the planned `search-panel` leg. Operator
> decision recorded in the flight log ("Operator decision: keep instant erasure, cut the
> cost").

## Objective

Keep the operator's requirement (a deleted, expired, purged or reset chat's text is erased from
the search index in the same transaction as that chat's delete, with FTS5 `secure-delete`)
while bounding how long erasure holds the global write lock: bulk deletes run in short chunks
of whole chats, the index is merged in the background so each erasure is cheaper, and the
costs are measured at 1x and 10x the 1,000-chat corpus. Also harden the timing script after
the data-directory incident.

## Context

- Flight log, Flight Director Notes: the INCIDENT entry, the "Correction to the FD re-index
  finding" and the "Erasure cost, measured with the commit" table. In short (47 MB index,
  1,000 chats): with `secure-delete` on, forgetting a median chat costs about 113 ms and a
  1,956-message chat about 4.2 s, a full re-index the same; appends about 2 ms. After an FTS5
  `optimize` (558 ms) forgetting costs about 28 ms and 1.2 s. Cost is per chat plus per row and
  grows with the index size, so it is not linear in rows. It lands inside the global write
  lock; `delete_older_than` (the retention sweep) and `delete_all_for_agent` remove many chats
  in one transaction today, so their hold is the sum.
- **Operator decision (2026-12-06)**: keep instant erasure (it matches the app's `PRAGMA
  secure_delete=ON` and `SECURITY-MODEL.md`'s scrub promise); cut the cost with chunked bulk
  deletes and a background merge; measure at 10x.
- Legs 1-2 landed (uncommitted), plus the re-index reorder fix (kept, harmless, tested).
- `chat_sessions` has no foreign key to `agents` (dropped in the schema rebuild around
  `schema.py` line 330), so nothing cascades: the explicit deletes of chats, proposals and
  fills in each path are load-bearing.
- **Data-directory incident**: an ad-hoc wrapper imported `the_one` before
  `scripts/chat_search_timing.py` set `THE_ONE_DATA_DIR`, so the run used the default data
  directory. The script validated its `--dir` argument, not what `settings` resolved.
- Module sizes: `repositories.py` 4117 of 4170 (53 lines of room), `app.py` 4067 of 4067,
  `retention.py` 98, `_chat_search.py` 515, `_chat_search_backfill.py` 171.

## Inputs

- `the_one/db/repositories.py`: `SQLiteAgentStore.delete` (forget by `agent_name`, ~475),
  `ChatSessionRepository.delete` (~3494), `delete_all_for_agent` (~3498), `delete_older_than`
  (~3529; selects ids outside its transaction, returns a superset: a chat bumped between the
  select and the delete is returned but not deleted), `purge_messages` (~3581).
- Callers that evict returned ids: `the_one/retention.py::run_purge_sweep` (~77-88) and
  `app.py::_run_purge_sweep_and_evict`; the agent delete route `api.py` (~1239); the manual
  purge route (find it from `run_purge_sweep`'s callers).
- `the_one/db/_chat_search.py` (`forget_chats(conn, where_sql, params)`: `where_sql` is a
  module-constant literal), `the_one/db/_chat_search_backfill.py` (the start-up task,
  `indexing()`, `stop_backfill`, `clear_for_test`), `the_one/db/_write_lock.py`.
- `tests/test_chat_search_erasure.py` (per-path erasure; the guard test's `ALLOWED_RUNTIME`
  asserts `names == present` for non-schema files, and `SCHEMA_SITE_COUNT`),
  `tests/test_chat_search_backfill.py`, `tests/test_chat_search_index.py`,
  `tests/test_chat_search_timing_script.py`, `tests/test_python_module_size.py`.
- FTS5: `INSERT INTO f(f, rank) VALUES('merge', N)`; a step that does no work moves
  `total_changes` by 1 (reviewer's probe on 3.45.1), a working step by 2 or more; `usermerge`
  (default 4) sets how many segments a level keeps; `optimize` collapses to one segment.

## Outputs

- **`the_one/db/_chat_chunks.py`** (new; keeps `repositories.py` within its ceiling): the
  chunked delete helper holding the `DELETE FROM chat_sessions` statement for bulk paths.
  - Selection by keyset (`id > last` in id order) over the path's condition, so the loop always
    terminates; a chat that stops matching is simply not deleted.
  - Each chunk is one `write_transaction` holding **whole chats only**: for each chat in turn,
    `forget_chats` then its proposals, fills and the chat row, every statement re-checking the
    path's condition (`agent_name = ?`, and for the sweep `updated_at < ?`) through constant
    literals with the ids passed as one JSON parameter (`id IN (SELECT value FROM json_each(?))`),
    so `forget_chats`'s literal-only contract holds. A chunk stops adding chats once it has held
    the lock about 200 ms (time-based, so it adapts to the index size), or at 50 chats, and
    always takes at least one chat (a huge single chat is a chunk of its own, reported). `await
    asyncio.sleep(0)` between chunks.
  - Ids are appended to a caller-supplied list as each chunk commits, so a failure in chunk N
    still leaves chunks 1..N-1's ids with the caller; `notify_sessions_changed()` runs once, in
    a `finally`, when any chunk committed.
- **`delete_older_than`, `delete_all_for_agent`** use the helper; return values unchanged (all
  ids; the sweep's superset semantic kept). On a failure they re-raise with the partial ids
  attached (an exception attribute, documented), and `retention.run_purge_sweep`, the manual
  purge route and `_run_purge_sweep_and_evict` evict those ids before propagating (in
  `retention.py` / the route, not `app.py` if avoidable; any `app.py` line counted against a
  raised ceiling with a reason).
- **`SQLiteAgentStore.delete`**: the existence check (`KeyError` before any write) stays first;
  then the agent's chats go through the helper in chunks; then the final transaction deletes
  proposals and fills of any chats created meanwhile, forgets and deletes those chats, then
  the agent row, as today. The returned and evicted ids are the chunks' plus the final
  transaction's. If it fails after a chunk, the agent remains with fewer chats; the route's
  error text is unchanged and evicts the partial ids; a retry completes (no `KeyError` from the
  started delete). Documented in its docstring and agents.md.
- Single-chat paths (`delete`, `purge_messages`, `/reset` via `update`) are unchanged.
- **Guard test**: `ALLOWED_RUNTIME` names the helper in `_chat_chunks.py`; entries whose
  statements moved out are removed (the test asserts the names equal what is present);
  `SCHEMA_SITE_COUNT` unchanged.
- **Background merge** (`_chat_search.py` + `_chat_search_backfill.py`):
  - `merge_index(conn)`: FTS5 incremental `merge` steps, each its own `write_transaction`,
    `await asyncio.sleep(0)` between, `N` chosen so one step holds the lock about 250 ms or less
    at 10x; stops when a step moves `conn.total_changes` by less than 2, or after a step cap of
    200. If measurement shows `merge` with the default `usermerge` does not reach most of
    `optimize`'s saving, set `usermerge` to 2 (a persistent index config) and re-measure. A
    one-shot `optimize` is used only if its lock hold is about 250 ms or less at 10x; otherwise,
    if bounded `merge` cannot get the saving, signal [BLOCKED] with the numbers (do not ship an
    unbounded hold). A no-op when the index is off.
  - One merge task at a time in `_chat_search_backfill.py`: `start_merge()` (idempotent; if a
    merge is already running it sets a "dirty" flag and the running task loops once more),
    started by the start-up task after a run that indexed or swept anything, and by
    `run_purge_sweep` (deferred import, so `retention.py` stays cold-importable) when it
    deleted anything; never awaited inline by the sweep. `indexing()` is false during a merge.
    `stop_backfill` cancels and awaits it; `clear_for_test` clears it. A cancelled step rolls
    back alone.
- **Timing script** (`scripts/chat_search_timing.py`):
  - Safety: after importing `the_one`, before `init_db` or any database call, it exits non-zero
    unless `Path(settings.data_dir).resolve()` is inside the resolved `--dir`, and unless the
    database path it will open is inside it too. Documented: `settings` is resolved at first
    import, so the script must set `THE_ONE_DATA_DIR` before that import, and an importer that
    loads `the_one` first is refused, not followed. A test runs it in a subprocess that imports
    `the_one.config` with a different `THE_ONE_DATA_DIR` first and then calls the script's
    `main`, and asserts the refusal and that the other directory gets no database file.
  - `--scale N` (1 = 1,000 chats, 10 = 10,000). Build and index the corpus once, checkpoint, then
    run each destructive scenario on its own copy of the database file. The script wraps
    `write_transaction` (inside the script only) to record each lock hold. It reports: build
    and backfill time; for the retention sweep over a third of the chats and for
    `delete_all_for_agent` on an agent with many chats, the chunk count and the max and p95
    lock hold, before and after a merge; a single forget (median and the largest chat) and a
    full re-index (median and largest), before and after a merge; an append; the merge (total
    time, steps, max step hold, the `usermerge` used); search and route p95.
- **Docs**: `the_one/agents.md` "Chat search index (M38 F2)" (chunking, its time budget, the
  partial-failure eviction, the agent delete's partial state, the merge task, that a single
  huge chat's erasure is still one unsplittable hold, the measured costs); `SECURITY-MODEL.md`'s
  index paragraph (erasure still in the same transaction as each chat's delete; bulk deletes are
  chunks of whole chats; a failed bulk delete leaves no chat deleted without its index erased).

## Acceptance Criteria

- [ ] **Erasure unchanged.** Every erasure test passes unchanged in meaning (fts5vocab instance
  rows, `chat_search_fts_content`, config `secure-delete=1`, the physical byte tests, the route
  returning nothing), including for chats deleted in the second and later chunks and after a
  merge.
- [ ] **Chunking.** With more chats than one chunk: `delete_older_than` and
  `delete_all_for_agent` delete and erase all of them and return every id; the write lock is
  released between chunks (a concurrent save interleaves between two chunks); a chat saved
  during the sweep with a newer `updated_at` is not deleted, keeps its index, and is still
  returned (the superset semantic); a huge single chat is a chunk of its own; no chunk mixes a
  chat's delete and its erasure across transactions. Falsify one chunking test by reverting to
  a single transaction.
- [ ] **Partial failure.** A failure injected after the first chunk: the first chunk's chats are
  deleted and erased, the exception carries their ids, the sweep's and the agent route's
  callers evict them, `notify_sessions_changed` fired, and no other chat lost its index.
  `SQLiteAgentStore.delete` interrupted after a chunk leaves the agent row; a retry completes.
- [ ] **Merge.** `merge_index` reduces `chat_search_fts_data` rows on a fixture with several
  segments (indexed in several transactions), stops by the `total_changes` rule or the cap,
  leaves search results identical (same ids and snippets for the planning query set), keeps
  erasure intact, is a no-op with the index off, runs after the start-up task and after a
  purge sweep that deleted something, never runs twice at once (the dirty flag re-runs it),
  keeps `indexing()` false, and a cancelled step rolls back.
- [ ] **Script safety.** The subprocess test shows the script refuses when `settings` resolved
  elsewhere and creates nothing there; its existing refusals still pass.
- [ ] **Measured, 1x and 10x.** `--scale 1` and `--scale 10` run once each, sequentially, in
  background shells with a timeout, in scratch directories under `$HOME` that the script
  creates and the Developer deletes afterwards, never concurrently with other test runs,
  `uptime` recorded. The flight log records every number in Outputs. Targets at 10x: max
  chunk hold about 250 ms or less for the sweep and the agent delete (a single huge chat
  excepted and reported); max merge step hold about 250 ms or less. At 1x: route p95 under 300
  ms; appends about 2 ms. A missed target is reported with its numbers ([BLOCKED] if meeting it
  needs a design change).
- [ ] **Gates.** `THE_ONE_TEST_NETNS=1 make test-unit` passes with the usual skip count; ruff
  clean; the module-size test passes (any ceiling raised by exactly the lines added, with a
  reason; the new module under 800 lines).
- [ ] **Docs.** agents.md and SECURITY-MODEL.md describe what shipped.

## Verification Steps

- `PYTHON=.venv/bin/python bash scripts/run-tests.sh tests/test_chat_search_erasure.py
  tests/test_chat_search_backfill.py tests/test_chat_search_index.py
  tests/test_chat_search_api.py tests/test_chat_search_timing_script.py -x --timeout 120`
- `THE_ONE_TEST_NETNS=1 make test-unit`
- `.venv/bin/python scripts/chat_search_timing.py --dir $HOME/chat-search-timing-1x --scale 1`,
  then `--scale 10` in `$HOME/chat-search-timing-10x` (background, with a timeout); delete both
  directories afterwards.

## Implementation Guidance

1. **Script safety first**, with its subprocess test, before any measurement.
2. **Measure the merge** on a scratch copy of a 1x database whose index has several segments
   (built in many transactions, as the backfill does): `merge` at a few `N`, default and
   `usermerge=2`; per-step hold, total time, and the forget cost after it, against `optimize`'s
   558 ms and 4x. Pick `N` and `usermerge`.
3. **The chunk helper** in `_chat_chunks.py`, then the three bulk paths, the partial-id
   exception attribute and the callers' eviction.
4. **The merge task** and its two triggers.
5. **Tests, then the 1x and 10x runs**, then docs and the flight log. Building 10,000 chats is
   mostly cheap appends (the 1x backfill took 5 s); the destructive scenarios are the long
   part.

## Edge Cases

- A chat saved during the sweep: not deleted, still returned.
- New chats for an agent created while the agent is being deleted: the final transaction
  deletes them with the agent row. A creator that keeps adding chats could delay
  `delete_all_for_agent` (accepted; the keyset still ends the loop).
- Shutdown during a chunked delete or a merge: each chunk or step rolls back alone; the next
  sweep or start finishes the work.
- The index off: chunking still works (forget deletes docs rows only); the 50-chat cap bounds a
  chunk; no merge.
- A huge single chat: one chunk; its erasure time is reported, not split.

## Crew safety (every process this leg runs)

Never import `the_one` in a process before `THE_ONE_DATA_DIR` points at a scratch directory:
set it in the command's environment (`THE_ONE_DATA_DIR=$HOME/... .venv/bin/python ...`), and
have any ad-hoc script assert `settings.data_dir` is that directory before its first database
call. Never port 8484 or 8485 or the default data directory.

## Design Review

Developer (Sonnet), 2026-12-06: approve with changes; two high, seven medium, three low, all
applied. The highs: a fixed 400-row chunk budget would hold the lock for about 0.8-2 s, so
chunks are now time-based (about 200 ms, whole chats, a 50-chat cap); chunking broke the
eviction contract on failure, so committed chunks' ids reach the callers, which evict them
(a stale in-memory session could otherwise re-save an erased chat). Also: `merge` versus
`optimize` (`usermerge=2` as a measured variant; an `optimize` hold over 250 ms at 10x is
[BLOCKED], not shipped); `json_each` keeps `forget_chats`'s literal-only contract; a new
`_chat_chunks.py` module for size; the merge task's lifecycle (dirty flag, `indexing()` false,
cancellation); the agent delete's explicit statements (no cascade); a build-once,
copy-per-scenario timing design with a lock-hold wrapper; a subprocess test for the script's
safety check; keyset paging so the delete loops terminate. The reviewer's estimate of a 30-60
minute 10x build was based on erasure costs; building is appends (1x backfill: 5 s). No second
cycle: every fix was specified and the approach is unchanged; the flight-end Reviewer covers it.

## Citation Audit

Checked against the working tree on `flight/02-search-and-filter` (2026-12-06):
`repositories.py` forget call sites (475, 3494, 3520, 3571, 3595), `delete_all_for_agent`
(3498), `delete_older_than` (3529), `purge_messages` (3581-3601); `retention.py` lines 77 and
88; `app.py::_run_purge_sweep_and_evict` and `_chat_history_purge_loop`; `api.py` agent delete
(~1239, per the reviewer); module sizes from the reviewer's count. All present as cited.
