# Flight Log: Search and filter the Chats list

**Flight**: [Search and filter the Chats list](flight.md)

## Summary

*(Planning.)*

---

## Planning Notes

- **2026-12-06.** Designed at `af60ecfa` after Flight 1 merged (#415), on ATC's instruction
  and with the operator's answers. A read-only code survey covered the Chats list, the `App.ui`
  controls, the list routes, the message blob and its writers, FTS5, the size ceilings and the
  test helpers. A probe measured the search options before the design depended on them (Flight 1
  debrief: probe environment premises at planning time).
- **Operator answers (2026-12-06).**
  - A search index is acceptable, including its disk space.
  - "We have to make sure that expired chats are deleted from the index when they are deleted
    from the db." → DD5.
  - Message text is the operator's messages and the agents' replies only → DD2.
  - Connector chats are searchable → DD2.
  - No per-flight HAT; Flight 3 covers both flights.
- **Search probe** (2026-12-06; scratch database, real `ensure_schema` and `encode_messages`,
  SQLite 3.45.1; host heavily loaded by another project, load 23-26 then 8-12 on 20 cores).
  - Data: 1,000 chats, 33,004 user and assistant messages, 99.3 MB of blobs (median 47 KB, p99
    614 KB, largest 12 MB); user and assistant text 29.8 MB; about 30% of turns carry tool
    output of 200 B to 50 KB.
  - Query time, ms, median / p95 (loaded host, warm):

    | Approach | Time |
    |---|---|
    | `instr(lower(messages), ?)` over the blob | 164 / 293 |
    | `messages LIKE '%q%'` | 62 / 157 |
    | `json_each`, user and assistant text | 409 / 435 |
    | Python, real codec decode | 558 / 574 |
    | FTS5 per chat, trigram | 12.5 / 22 |
    | FTS5 per message, trigram | 18 / 65 |
    | FTS5 per message, unicode61 | 0.3 / 9 |

  - The blob scans miss accented text (the codec's `json.dumps` stores `café` as an escape) and
    match tool output and JSON keys.
  - Trigram cannot use its index below 3 characters: a 2-character query is a 30-70 ms scan and
    matched 963 of 1,000 chats.
  - `trigram remove_diacritics 1` works on 3.45.1 ("cafe", "CAFÉ" and "resum" all match).
  - Index size for 30 MB of text: per-message trigram 141 MB (build 9-16 s), per-chat trigram
    100 MB, per-message unicode61 54 MB.
  - Re-index one chat on save, FTS time: per-message trigram 21 ms typical, 456 ms for a chat
    with about 1 MB of text; text extraction adds 0.1-3 ms.
  - Snippets for 50 hits: 1-2 ms per-message, 15-18 ms per-chat.
  - The server's `list_summaries` query ran in about 17 ms median for scale.
- **Choice.** Per-message trigram: substring matching that folds case and accents, a bounded
  query tail, cheap snippets, and an append path that keeps a typical save cheap.
- Behavior spec drafted: `tests/behavior/chats-search-filter.md` (DD14).
- **Design review, cycle 1 (Architect, Opus): approve with changes.** Three high issues, all
  applied:
  - A plain FTS5 delete leaves the deleted chat's trigrams in the index's segment blobs (live
    pages, so `PRAGMA secure_delete` does not zero them); reproduced on 3.45.1. Now FTS5
    `secure-delete` (DD3), an erased-text unit check and behavior-spec observable (DD5), and
    `SECURITY-MODEL.md` in the docs list.
  - The Concourse CI image ships SQLite 3.40.1 (below `remove_diacritics` 3.45 and
    `secure-delete` 3.42), and the Linux package's SQLite comes from uv's Python in the build
    Dockerfile, not the runner. Now DD3a: the index requires 3.45, with no fallback tokenizer;
    below it, no index and `available: false`; `requires_chat_search` skips index tests in CI;
    a squawk to move the CI image. Checked at planning: python-build-standalone Pythons on this
    host ship SQLite 3.50.4; the packaging runs' doctor artifacts have expired, so Windows and
    macOS are re-checked at Leg 1.
  - Races: an `update` racing a delete, a backfill reading a deleted chat, and reused `doc_id`s.
    Now index only on one changed row, re-check inside the backfill's transaction,
    `AUTOINCREMENT`, and clear a doc's range before writing (DD4, DD6).

  Medium and low issues, all applied: the savepoint opened after the chat statement, with a
  re-raise when the outer transaction is gone; clearing the index on delete without a savepoint
  (a failure fails the delete); no startup `optimize`; extraction before the lock; measuring on
  a `get_connection` connection; whitespace collapsed in extracted text; DD9's missing control
  extensions (menu `setItems`, button `setLabel`, the list pane's snippet as item data with a
  patch, announcement and empty-state action); the reset trigger (`onCommit` from another
  destination); no new guide topic (a topic list change is platform prompt text);
  `SQLiteAgentStore.delete`; `/reset` saves `[system]`; `delete_older_than` clears by its own
  condition; ordering by `updated_at`; extraction never raises and an unusable index turns
  search off; `mark_read` measured at 1,000 (Flight 1 carry-forward); 1,000-chat seeding by
  sqlite3 before start then the backfill; a wider guard-test scan; `api.py` and
  `diagnostics.py` size notes. The behavior spec reads the index from the venv's Python (the
  host's `sqlite3` CLI has no FTS5).
  - Suggestions taken: Leg 1 split into `index-core` and `search-route`; the backfill in a
    helper module; byte-sized batches; the doctor capability probe fails under `--strict`.
  - Questions answered in DD10 and DD9: the pending row is exempt and stays first; the snippet
    is the row's description, not its name; "All agents" is checked when none is chosen and
    clears the choice; message types follow the transcript (DD2); an unusable index never
    blocks a delete (DD5).
- **Design review, cycle 2 (Architect, Opus): approve with changes.** It probed the cycle-1
  fixes on 3.45.1: `secure-delete` persists and erases trigrams; the savepoint-after-statement
  plan works under the project's aiosqlite setup. Three high issues, all applied:
  - `the-one doctor` has no `--strict`, and `_probe_fts5` is pinned by `tests/test_doctor.py`.
    Now a separate `chat search` gate, hard only in a frozen build, with its name added to the
    packaging needles (DD3a).
  - Concourse runs every browser lane on each push to `main` (`ci/README.md`) on SQLite
    3.40.1. `requires_chat_search` now covers browser tests too (DD3a).
  - FTS5 prefix-compresses terms, so a raw byte search for a deleted word is unsound in both
    directions. Now logical checks (`fts5vocab` instances, content, config) on every path and in
    the behavior spec, plus one controlled physical unit test with a control (DD5).

  Medium and low issues, all applied: v61 creates only the docs table and `ensure_index`
  creates the FTS table at startup when capable, so a data directory first used below 3.45 gets
  an index later (DD3); a failure deletes the chat's docs row instead of marking it stale (the
  `stale` column is gone), so text a `/reset` cleared never comes back; error classification for
  the unusable state, which never blocks a delete (DD4, DD5); deletes clear the index before the
  chat statement through one `forget_chats` helper; the query function moves into Leg 1 so its
  delete-path tests can assert on it; the multi-select menu's `setItems` updates in place by key
  and keeps focus, and a click outside does not move focus (DD9); `setLabel` keeps the visible
  text in the accessible name; the reset handler tracks the previous destination itself
  (`onCommit` passes only the new one); the guard regex matches `messages\s*=`; the savepoint
  error path checks `in_transaction` first; the backfill re-checks a cheap fingerprint under the
  lock; `SECURITY-MODEL.md` keeps its WAL scope; the Agent trigger's name; the behavior spec's
  leg numbers.
- Two review cycles used (the skill's maximum). The remaining changes were local edits the
  second review specified; no third review.

---

## Leg Progress

### Leg 1 `index-core` (landed, uncommitted)

- **Built.** `the_one/db/_chat_search.py` (473 lines): capability probe, per-connection state,
  `migrate_v61`, `ensure_index` (runs at the end of `ensure_schema`), `extract`/`extract_texts`,
  `index_chat` (savepoint, append or full, failure rules), `forget_chats`, `search`, snippet.
  `schema.py` v61 (+12 lines), `repositories.py` (`create`/`update` index; six paths call
  `forget_chats`; 4117 of 4170), `diagnostics.py` `chat search` gate (+21), ceilings raised
  (`schema.py` 3479, `diagnostics.py` 1385). Docs: agents.md section, SECURITY-MODEL.md, CLAUDE.md.
- **Tests.** New: `test_chat_search_index.py` (42), `test_chat_search_erasure.py` (26: seven
  paths x erasure, seven x two unusable modes, non-unusable failure fails the delete, physical
  byte test with control, real-index byte test, guard test and its synthetic proof), two doctor
  tests, helper `tests/_chat_search_fixtures.py` (`requires_chat_search`). Version pins moved to 61.
- **Falsified.** Removing `forget_chats` from `delete`, `delete_older_than`, `purge_messages` and
  `SQLiteAgentStore.delete` each failed the matching tests; removing the no-indexed-message rule
  failed the `/reset` tests; removing the `secure-delete` insert failed the real-index byte test
  and the config checks; the physical test with `secure_delete=False` failed; a rogue
  `DELETE FROM chat_sessions` method and a weakened scan regex each failed the guard tests.
- **Measured save cost** (28 KB chat, 60-word user and 120-word assistant turns, `PRAGMA
  secure_delete=ON`, WAL, medians of 30): create 2.5 ms vs 1.1 ms unindexed; append save 2.1 ms
  vs 1.4 ms; full re-index save 38 ms vs 1.3 ms.
- **Deviations.** (1) The append digest of the prefix is computed under the lock from the
  already-extracted texts, not beforehand (a cheap hash). (2) Unanticipated pins moved: schema.py
  imports `the_one.db._chat_search` (added to `tests/test_schema_frozen_imports.py` ALLOWED);
  `tests/test_chat_search_index.py` joined `ALLOWED_DIRECT_CALLERS`; `chat search: OK` sits last
  in `build.ps1`'s list (after `child spawn`) because `windows_test_copy.NEEDLES` must be a prefix,
  so `test_needles_match_build_ps1_list` and the recipe test expect that order. (3) The guard's
  DROP TABLE strings are inside `ensure_schema`, so schema.py's five sites are all `ensure_schema`.
- Windows and macOS SQLite versions: not observed (no packaging run).

### Leg 2 `search-route` (landed, uncommitted)

- **Built.** `_chat_search.sweep_orphans` (range delete per orphan doc, then docs rows, then a
  scan deleting FTS rows with no docs row; docs-only with the index off) and the batched snippet
  read (one `rowid IN (...)` query per 500 hits) in `_chat_search.py` (511 lines).
  `db/_chat_search_backfill.py` (171): keyset backfill newest first, 2 MB batches, extraction in
  a thread, per-batch `write_transaction` with re-check, `start_backfill` / `stop_backfill` /
  `indexing` / `clear_for_test`. `interfaces/web/chat_search_api.py` (59): `GET /api/chat/search`,
  attached in `api.py` (5033 of 5040). `app.py` start and stop calls (+10 lines; ceiling 4057 ->
  4067 with its reason). `tests/conftest.py::reset_lifespan_singletons` clears the task state.
  `scripts/chat_search_timing.py` and its refusal test. agents.md section extended.
- **Tests.** New: `test_chat_search_backfill.py` (15: sweep x2, backfill order, no-text stall,
  delete and save races, byte cap, thread, index off, lifecycle x4, real lifespan),
  `test_chat_search_api.py` (11 incl. the unit-tier 1,000-chat timing, about 6 s),
  `test_chat_search_timing_script.py` (6). The erasure file's seven path tests also assert the
  route returns nothing for the victim and the bystander still. Unit tier:
  12,907 passed, 15 skipped (the `THE_ONE_TEST_NETNS=1` count), 0 failed. Ruff check and format
  clean.
- **Falsified.** Sweep erasure: removing only the range delete does NOT fail the test (the
  trailing orphan-FTS scan also erases that range; the range delete is belt and braces, as the
  leg specified); removing both fails it (yes). No-text stall: swapping keyset paging for a plain
  LIMIT page hangs the test (yes). Route no-echo 422: switching to FastAPI `Query(max_length=200)`
  fails both overlong cases (yes).
- **Timing** (`scripts/chat_search_timing.py`, once; host 1-minute load 0.30 before the run,
  about 1.0 after; 47.2 MB of messages JSON in 1,000 chats, heavier than the planning probe):
  build with indexing on save 5.5 s; backfill of 1,000 chats 4.99 s; `search` p50/p95: common word
  233.1/238.0 ms (1,000 hits), rare word 3.8/4.2, 3-char prefix 227.5/236.1 (1,000 hits), phrase
  33.2/37.1, accented 39.9/42.3, all 40.8/236.5; route p50 39.5, p95 248.2 ms (target 300:
  met, no further batching needed); append save of an 88 KB chat p50 2.4 / p95 4.6 ms; full
  re-index p50 696.7 / p95 729.0 ms; `mark_read` of 1,000 unread chats 90.8 ms (one write
  transaction, so the lock is held that long).
- **Finding for the Flight Director.** A full re-index save is far slower than Leg 1's 38 ms
  (697 ms for an 88 KB chat) when the index is big (47 MB corpus): deleting a chat's rowid range
  under `secure-delete` in a large index dominates. Appends are unaffected. It holds the write
  lock that long, but only on edits or `/reset`-style rewrites, not normal turns. Not a leg
  criterion; flagged, not changed.
- **Fix: full re-index order (FD finding).** `_write_index`'s full path now deletes the old docs
  row, inserts a new one (new `doc_id`), inserts the rows, then `_delete_range`s the old range;
  docstring comment says why. New test
  `test_full_reindex_inserts_into_a_new_range_before_deleting_the_old` (falsified: swapping the
  order back fails it, yes). No existing test pinned a stable `doc_id`; all 95 chat search tests
  passed. **It did not fix the timing**: timing script full re-index p50/p95 702.3/737.1 ms (was
  696.7/729.0; host load 0.63 before), append 2.5/4.9, search p95 240.4 ms, route p95 238.5 ms
  (under 300). Instrumented run: `_insert_rows` about 1 ms, `_delete_range` about 1.3 ms,
  `_write_index` about 3 ms, but `index_chat` about 700 ms, so the cost is the savepoint `RELEASE`
  (FTS5 flushes its pending rows then), not the statements. The FD probes ended in `ROLLBACK`,
  so they never measured the flush. Needs a decision (see report).
- **Deviations.** (1) `start_backfill` reads `connection._connection` to set `indexing`
  synchronously (it is sync; `_connection` None counts as available). (2) The route's cheap raw
  length cap is 1,000 characters (before any regex); the trimmed 200 limit follows in
  `normalize_query`. (3) The 401 without credential is covered by `test_credential_gate.py`, not a
  new test (the shared app has no gate). (4) The 1 MB `q` case calls the route function directly,
  since httpx refuses URLs over 65,536 characters.

### Leg 5 `erasure-cost` (landed, uncommitted)

- **Built.** Script safety first: `scripts/chat_search_timing.py` now verifies, before any database
  call and before it creates its directory, that `settings.data_dir` and `settings.db_path`
  resolve inside `--dir` (`verify_resolved_settings`; `settings` is resolved lazily at first
  access, not at `import the_one.config`, so the subprocess test touches `settings` first). New
  `the_one/db/_chat_chunks.py` (153 lines): `delete_chats_chunked` (keyset pages of 50 ids, one
  `write_transaction` per chunk of whole chats via `_delete_one`: proposals, fills, `forget_chats`,
  chat row, each re-checking the condition with the id as a `json_each` array; time budget 0.2 s;
  predicted-cost guard; `sleep(0)` between chunks; ids appended per committed chunk;
  `partial_chat_ids` on failure; one `notify_sessions_changed` in a `finally`). `delete_older_than`,
  `delete_all_for_agent` and `SQLiteAgentStore.delete` use it (the agent delete: existence check,
  chunks with `notify=False`, then one final transaction for late chats and the agent row; a
  failure past a chunk leaves the agent, pushes `sessions_changed`, a retry completes). Callers
  evict partial ids: `retention.run_purge_sweep` (deferred import of `_evict_deleted_sessions`,
  includes earlier agents' ids), `delete_agent` and `delete_agent_chat_sessions`
  (`api._evict_partial_chats`); `app.py` untouched. Background merge: `_chat_search.merge_step`
  and `_chat_search_backfill.merge_index` / `start_merge` / `_merge_run` (one task, dirty flag,
  started after a start-up run that indexed or swept and by `run_purge_sweep` when it deleted;
  `stop_backfill` and `clear_for_test` handle it). The timing script was rewritten for `--scale`,
  build-once (unindexed, then backfill) and a copy of the database file per destructive scenario,
  before and after a merge, with a `write_transaction` hold recorder and chats-per-chunk counts
  (`--build-only` for probes).
- **Tests.** New `tests/test_chat_search_chunks.py` (16) and `tests/test_chat_search_merge.py` (12),
  `tests/test_chat_search_timing_script.py` +2 (subprocess refusal, in-process verify); the guard
  test's `ALLOWED_RUNTIME` drops the two repository methods and names `_chat_chunks.py::_delete_one`
  (`SCHEMA_SITE_COUNT` unchanged); `test_agent_delete_cascade.py` atomicity test rewritten (see
  deviations). Unit tier `THE_ONE_TEST_NETNS=1 make test-unit`: 12,938 passed, 15 skipped (the
  expected count under the netns), ruff check and format clean. Module sizes: `repositories.py`
  4098 (ceiling lowered 4170 to 4098), `api.py` 5048 (ceiling raised 5040 to 5048: the partial-id
  eviction helper and two route wrappers), `app.py` 4067 unchanged, `_chat_search.py` 550,
  `_chat_search_backfill.py` 240, `retention.py` 127, `_chat_chunks.py` 153.
- **Merge measurement (probe on a copy of the 1x and 10x masters, plain `sqlite3`).** Default
  `usermerge` (4): `merge` does nothing on a backfilled index (one no-op step, no saving). With
  `usermerge` 2 at 1x (44 MB, 11,706 data rows): `optimize` 466 ms in one hold, forget median 66 to 27 ms,
  largest 5.0 to 1.6 s; `merge` N=16: 532 steps, 1.19 s, max step 61 ms, forget 34 ms / 2.05 s;
  N=64: 194 steps, max 60 ms; N=256: 60 steps, max 68 ms, 30 ms / 2.0 s; N=512: 31 steps, max 102 ms;
  N=1024: 17 steps, max 115 ms, 32 ms / 2.1 s; N=2048: 9 steps, max 145 ms. At 10x (584 MB, 147,928
  rows; baseline forget median 241 ms, largest 19.5 s): N=256: 397 steps, 9.8 s, forget after 61 ms /
  3.0 s; N=1024: 139 steps, 9.8 s, 55 ms / 2.9 s; N=1, 4, 16, 64 all about 9-10 s total. The max step
  at 10x was 0.7-1.6 s for every N (even N=1), at one early step; with `PRAGMA wal_autocheckpoint=0`
  the same N=64 run's max step was 311 ms and the rest at most 52 ms, so the outlier is the WAL
  auto-checkpoint landing on that commit (a fresh copy has a large WAL to fold), not the merge
  step size. **Chosen: `usermerge` = 2, N (`MERGE_PAGES`) = 1024, cap 200 steps** (10x needs about 140).
  `optimize` is not used (one 0.47 s hold at 1x, longer at 10x).
- **Final 1x run** (`--scale 1`, `uptime` at start `13:30:46 load average: 3.04, 2.98, 2.10`: it began
  right after the unit tier, so its holds are noisy; an earlier 1x run on the same code but the
  pre-floor chunk guard, load 0.7-1.0 at start, is quoted where it differs). Build 2.4 s (unindexed),
  backfill 4.9 s (1,000 chats, 12,252 data rows, 43.7 MB). Search p95 244.6 ms. **Route p95 240.5 ms
  (target under 300: met).** Append p50 2.9 ms, p95 6.2 ms (target about 2 ms: 2.5-2.9 ms in the three
  runs, not exactly 2; unchanged by the work, leg 2's figure was about 2 ms on a smaller chat).
  Full re-index of a typical chat p50 468 ms. `mark_read` of 1,000: 92 ms. Merge: 19 steps, 12,326 to
  11,165 data rows, wall 3.2 s, p95 step 163 ms, **max step 911 ms in the loaded run, 196 ms in the
  quiet run** (target about 250 ms or less). Scenarios (holds; "multi" = chunks of 2+ chats, "single"
  = one-chat chunks):

  | 1x scenario | before merge | after merge |
  |---|---|---|
  | retention sweep, 334 chats | 332 chunks, 65 s total; multi max 414 ms (2 chunks); single p95 262 ms, max 10.4 s | 238 chunks, 20 s; multi max 266 ms (67); single p95 85 ms, max 1.6 s |
  | `delete_all_for_agent`, 333 chats | 323 chunks, 49 s; multi max 929 ms (9); single p95 244 ms, max 9.9 s | 307 chunks, 15 s; multi max 249 ms (17); single p95 108 ms, max 1.6 s |
  | agent delete, 167 chats | 167 chunks, 20 s; multi max 1.49 s (1); single p95 170 ms, max 1.28 s | 167 chunks, 6.7 s; multi max 327 ms (1); single p95 57 ms, max 346 ms |
  | forget, median (26 KB) / largest (3.4 MB) | 124 ms / 9.6 s | 44 ms / 1.7 s |
  | full re-index, median / largest | 130 ms / 7.7 s | 49 ms / 4.1 s |
  | 20 appends to a typical chat (save p50) | 7.0 ms (loaded; 3.3 in the quiet run) | 3.3 ms |

- **Final 10x run** (`--scale 10`, 10,000 chats, 635 MB of JSON, `uptime` at start `13:35:29
  load average: 1.00, 1.82, 1.83`; ran about 16 minutes). Build 28 s, backfill 83.8 s (147,784 data
  rows, 584 MB). Search p95 1,537 ms (common words and 3-character prefixes 1.5 s; the 1x target
  does not apply, recorded for the record), route p95 1,548 ms, append p50 2.5 ms, `mark_read` of
  10,000: 886 ms. Merge: 139 steps, 147,928 to 145,001 rows, wall 9.0 s, p95 step 80 ms, **max step
  485 ms** (target about 250 ms: missed, by one step that coincides with the WAL auto-checkpoint
  per the probe).

  | 10x scenario | before merge | after merge |
  |---|---|---|
  | retention sweep, 334 chats | 332 chunks, 167 s; multi max 707 ms (2); single p95 672 ms, max 32.8 s | 300 chunks, 50 s; multi max 873 ms (32); single p95 425 ms, max 5.5 s |
  | `delete_all_for_agent`, 333 chats | 329 chunks, 136 s; multi max 728 ms (4); single p95 886 ms, max 35.7 s | 319 chunks, 32 s; multi max 897 ms (11); single p95 195 ms (253 ms over all chunks), max 4.9 s |
  | agent delete, 167 chats | 167 chunks, 52 s; multi max 4.5 s (1); single p95 446 ms, max 3.7 s | 167 chunks, 14 s; multi max 831 ms (1); single p95 114 ms, max 1.28 s |
  | forget, median (25 KB) / largest (3.6 MB) | 269 ms / 19.7 s | 285 ms / 3.4 s |
  | full re-index, median / largest | 372 ms / 17.8 s | 176 ms / 6.8 s |
  | 20 appends to a typical chat (save p50) | 3.5 ms (p95 38.6; max hold 456 ms) | 3.7 ms (p95 8.3; max hold 651 ms) |

  An earlier 10x run, before the guard's cost floor was added (load 1.3 at start, merge 139 steps,
  max step 865 ms), showed sweep chunks after merge: single p95 180 ms, multi max 9.4 s (a chat the
  rate learned from one cheap chat let in); the floor (`_FLOOR_RATE` = 2 microseconds per byte)
  fixed that case. The 10x numbers vary by a factor of 2 between runs on this host.
- **Targets at 10x, honestly.** Max merge step about 250 ms or less: **missed** (485 ms; 865 ms in the
  earlier run; 311 ms with the checkpoint disabled in the probe). Max chunk hold about 250 ms or
  less for the sweep and the agent delete: **not met.** A chunk of 2+ chats is bounded by the
  prediction, not exactly (multi max 873 ms sweep, 831 ms agent delete after merge); a one-chat
  chunk is the chat's own erasure and is not splittable: p95 425 ms (sweep) and 114 ms (agent
  delete) after merge, and the median chat alone costs 285 ms after merge at 10x, so a 250 ms bound
  cannot hold for ordinary chats at that index size with `secure-delete` instant erasure. The huge
  chats (3.6 MB) cost 3.4 s to 5.5 s each after merge and 20 to 36 s before. The merge cuts total
  erasure time by 3 to 4 times (sweep 167 to 50 s, bulk 136 to 32 s, agent 52 to 14 s) and the
  locks are released between every chat or few chats, but the lock is still held for hundreds of
  milliseconds per chat at 10x. Meeting 250 ms there would need a different erasure design (for
  example a deferred, bounded erase), which is the operator's decision to reopen; landed as
  specified. At 1x the same sweep's single-chat p95 is 85-262 ms and multi-chat max 266-414 ms.
- **Falsification.** Chunking: yes (page limit raised to 10^9, one transaction: 9 chunk tests
  fail, among them the interleave test via the chunk count). Partial-failure eviction: yes (drop
  `partial_chat_ids` in `retention._evict_after_failure`: `test_a_failed_sweep_evicts_the_chunks_it_committed`
  fails). Merge no-work stop: yes (remove the `if not worked: break`: `test_merge_stops_when_a_step_does_no_work_not_at_the_cap`
  fails, 200 steps). Script-safety subprocess test: yes (with `verify_resolved_settings` replaced by
  `pass` the subprocess ran the whole 1x build and the test failed at its 120 s subprocess timeout;
  it wrote its database to the other directory, a pytest tmp dir). Each edit was put back.
- **Deviations.** (1) `SQLiteAgentStore.delete` is no longer one transaction: the Sortie 20
  atomicity test (`test_a_failure_mid_transaction_leaves_everything_unchanged`) asserted "deleted
  together or not at all" and was rewritten to the leg's contract (agent stays, its chats are gone,
  everything else untouched, retry completes); `SECURITY-MODEL.md` and agents.md's Sortie 20 store
  paragraph updated. (2) Chunk selection also reads each chat's byte size, and the chunk stops short
  of a chat whose predicted cost (worst seconds-per-byte seen, floored at 2 microseconds per byte,
  bytes floored at 4 KB) would pass the budget: not in the leg, added because the post-chat time check
  alone let a chunk run 1 s past its 0.2 s budget (first 1x run: multi max 10.8 s). (3) The script builds
  the corpus unindexed and backfills (the old "index on save, drop, backfill" took over 20 minutes at
  10x in the `DELETE`, an erasure measurement of its own); `--build-only` and `master.db` were added
  for probes; the destructive groups are 333/333/167 chats at every scale. (4) The first merge step
  writes `usermerge` (`merge_step(..., configure=True)`), nothing writes it at index creation.
  (5) Contended `asyncio.Lock` binds to the first loop that waits on it, so the two new test files
  reset the write lock per test. (6) The probe and the build-only runs used plain `sqlite3` /
  the script's directories under `$HOME` (`chat-search-timing-*`), all removed; the default data
  directory was not touched (its `the-one.db` mtime stayed at 11:54, before this leg's work).

### Leg 3 `list-controls` (landed, uncommitted)

- **Built.** Icons `sort-az`, `check-check`, `dot` (`icons.js`). `App.ui.button`: `pressed`
  (boolean only), `btn-toggle`, `setPressed`, `setLabel(btn, text, ariaLabel)`; pressed style
  scoped to `.btn-ghost.btn-toggle` / `.btn-outlined-primary.btn-toggle` (wash plus 2px inset
  `--accent` shadow; `Highlight`/`HighlightText` in forced colours). `App.ui.menu`: `multi`
  (`menuitemcheckbox`, `value`/`checked`/`count`, `popupLabel` required, toggle branch that
  stays open), `setItems` (per-node record, handlers read the current item, the focused node
  never moved), `setTriggerCount`, `setTriggerAriaLabel`. `App.ui.disclosure`: `note` and
  `setNote`. `App.ui.listPane`: `filterBlock`, `snippet` (`patchSnippet`), `setViewFilter`
  (inside `applyView`'s loop, `lastAnnounced`, focus fallback), `emptyAction`. CSS in
  `components.css`; inventory rows, registry note and `agents.md` paragraph updated; a new
  `test_list_control_pairs_pass_aa` in `test_design_tokens_a11y.py` pins the pressed border
  (3:1), pressed label, pill, count and note pairs in both themes.
- **Tests.** New contract files: `test_ui_button_toggle_contract.py` (28, contracts-controls),
  `test_ui_disclosure_note_contract.py` (20, contracts-controls), `test_ui_menu_multi_contract.py`
  (58, contracts-overlay), `test_ui_list_pane_chats_filter_contract.py` (58, contracts-overlay);
  each Chromium and WebKit. Unit tier: 12,940 passed, 15 skipped, 148 s (`THE_ONE_TEST_NETNS=1`).
  Static guards (inventory, ownership, library source, ui guards, token definitions, a11y,
  emitted classes) pass. Lanes: one full `--parallel 3` run (all 26 lanes, 3049 s,
  `THE_ONE_TEST_NETNS=1 THE_ONE_REQUIRE_WEBKIT=1`): contracts-overlay 724 passed 1 skipped
  (213 s), contracts-controls 1390 passed 4 skipped (466 s) plus 2 failed, chats 177 (411 s),
  chats-list 13 (86 s), chats-transcript 152, chats-widgets 32, agents 196, agent-tabs 221,
  agent-routines 84, library 118, connectors 49, knowledge 65, mcp 105, mcp-connection 102,
  routing 193, settings 126, settings-tools 174, providers 144, layout 128 (the narrow tabs and
  header menus), shared 365, contracts-chat 358, contracts-widget 156, contracts-widget-lifecycle
  113, gleepglorp-chat 84, gleepglorp-fill 45, gleepglorp-kinds 101 plus 1 failed. The 2
  contracts-controls failures were the existing `test_ui_disclosure_contract.py::test_accessible_names_meta_in_actions_out`
  pinning `aria-labelledby` at 2 ids (text, meta); the note id is now a third from
  construction (the leg's rule), so the pin became 3 (26 passed after). The gleepglorp-kinds
  failure, `test_flow_gleepglorp_fill_provider.py::test_a_change_across_key_taking_types_empties_the_key_and_save_stores_none`,
  passed in isolation (14 passed, 92 s): a load flake, recorded and accepted. Over budget on
  this host: providers 430/420 s, shared 434/420 s, contracts-widget-lifecycle 165/150 s.
- **Falsification (all yes).** Menu `setItems` rebuilding nodes: 4 tests fail. Snippet span
  without `aria-hidden`: 6 fail (not-in-name, armed row, description). Bare `[aria-pressed]`-style
  rule (dropping `btn-toggle` from the ghost selector): 8 fail (scoping, hand-set drawer shape).
  View-filter focus fallback skipped: 6 fail. All restored.
- **Deviations.** (1) `setLabel` takes an explicit `ariaLabel` and throws when it does not
  contain the text (stricter than DD9's `setLabel(btn, text)`; as the leg specifies). (2) The
  multi-only controller methods (`setItems`, `setTriggerCount`, `setTriggerAriaLabel`) are
  deleted from single-select menus, so the existing key-set pin in `test_ui_menu_contract.py`
  passes unchanged. (3) The computed name of a count item is "Writer , 3" (label and count are
  flex items, so engines add a space at each boundary); it is spoken "Writer, 3". Tests match
  `^Writer\s*,\s*3$`. (4) Plain-variant disclosure note floats right (its summary is not a flex
  row; `display:flex` would drop the native marker). (5) Item `count` is multi-menu only.
  (6) `announce()` dedupes by count only once a view filter is set; a query-only pane announces
  on every keystroke as before. (7) The empty title gets `tabindex="-1"` only when it is
  focused, so an unfiltered pane's DOM is unchanged.
- **Token over mockup.** The snippet is `--fg-secondary` (not `--fg-muted`): muted fails body AA
  on the selected-row wash, as for the meta line. The pressed border uses `--accent` (3:1 on
  the aside, `--bg`, `--surface` and the wash), no new token.

### Leg 4 `search-panel` (landed, uncommitted)

- **Built.** `areas/chat/chats-filter.js` (new, 564 lines; `App.chat.chatsFilter`): the controller
  and the panel (plain disclosure with the header note, `clearableInput`, "Include message text"
  toggle, the "Filter and sort" group with Unread, A-Z, the multi Agent menu and Mark read, the
  message-search note). `chats-list.js` takes `opts.filter` (filter block, `emptyText`,
  `emptyAction`, per-item `snippet`, A-Z flat list, `refilter()`); `instance.js` creates the
  controller (fetch through `App.api.fetchJson`, Mark read POST in chunks of 5,000, store
  refresh on success); `instance-render.js` calls `filter.update(rows, viewedId)` before the
  render. Layout CSS (`chats-filter-*`) in `chat.css`; `index.html` script; testid registry rows;
  inventory note; `agents.md` ("Chats list and agent picker", "Chat search index"); the guide's
  Chats paragraph (overview, 598 words of 600, traded against trims elsewhere in the topic);
  behavior spec finalized to `ready` (selectors section, step 12 and 13 corrected to the build:
  the unread-only view empties after Mark read). `chats-list` budget raised provisionally 300 ->
  480 s (four more files, one with a restart; quiet-host re-budget stays with the flight gate).
- **Tests.** New: `test_flow_chats_list_search.py` (9), `_filters.py` (10), `_mark_read.py` (5),
  `_search_timing.py` (1), `test_flow_narrow_chats_filter.py` (4: two sizes x two engines),
  helper `_chats_filter.py`. One existing pin updated: `test_flow_chat_list.py::
  test_chats_column_is_300px...` asserted "no `input` in the pane"; it now asserts no
  `.ui-list-pane-filter` (the panel's own search field sits in the filter block).
- **1,000-chat timing** (`test_flow_chats_list_search_timing.py`, host load about 4): n = 20
  samples, last keystroke to the hit row with its snippet visible, **p50 214 ms, p95 232 ms,
  max 235 ms** (includes the 150 ms debounce), against the 1 s bar.
- **Results.** Unit tier (`THE_ONE_TEST_NETNS=1 make test-unit`, uptime 1.96/5.42/10.24 at
  start): 12,940 passed, 15 skipped, 148 s. Lanes (`THE_ONE_TEST_NETNS=1
  THE_ONE_REQUIRE_WEBKIT=1`, three at once, load 2-4): chats-list 38 passed 166 s; chats 175
  passed + 2 failed (the pin above, fixed; the file re-run is in the final batch below) 382 s;
  chats-transcript 152 passed 390 s; settings 126 passed 350 s; shared 365 passed 378 s; layout
  132 passed 600 s (was 128 plus the 4 new). Final batch (load 1.5-4.9): contracts-overlay 724
  passed 1 skipped 205 s; chats-list again after reformatting 38 passed 165 s;
  `test_flow_chat_list.py` 13 passed 40 s (the two failures cleared). Static
  guards (`test_ui_guards`, `test_token_definitions`, `test_design_tokens_a11y`, ownership,
  inventory, nav helper, area size, guide, lanes): 618 passed. `ruff check` and `ruff format
  --check` clean.
- **Falsification (all yes).** Mark read sending every unread chat instead of the shown ones:
  `test_mark_n_read_acts_only_on_the_chats_shown` fails. Stale-response drop removed (apply every
  response): `test_stale_response_is_dropped_and_searching_state` fails. Reset on a new visit
  skipped: `test_reset_on_a_new_visit_but_not_inside_chats` fails. Mark read's `aria-disabled`
  swapped for `disabled`: all 5 mark-read tests fail. All restored by edit.
- **Provisional `chats-list` budget:** 480 s (measured 166 s for 38 tests at load 2-4 before the
  timing test's restart cost was counted in a second run).
- **Deviations.** (1) `update(rows, viewedId)` takes the viewed chat id (the leg's `update(rows)`),
  so Unread and Mark read follow the dot rule. (2) Opening an unread chat while Unread is on
  reads it (viewing), so its row leaves the filtered list; the chat stays open (the leg's
  accepted edge case, covered by a test). (3) The empty action is hidden by `chats-list.js`
  (`syncEmptyAction`, a testid lookup) while a search is pending, since the pane offers no
  option for it. (4) The `chats-list` Mark read has no `aria-label` (name = its label). (5)
  Tests seed unread state by writing `reply_seq` to the app database directly and forcing a
  store refresh; Playwright's `is_disabled()` counts `aria-disabled`, so the tests assert the
  absence of the `disabled` attribute instead.

### Review fixes (accessibility and code reviews; uncommitted)

- **A1 (blocking)** `ui/list-pane.js` `announce()` now dedupes on the announced text
  (`lastAnnounced` holds text), so "Searching message text…" then "No chats match." (both 0
  shown) both reach the polite status. Test:
  `test_flow_chats_list_search.py::test_zero_hit_search_announces_the_outcome_after_searching`
  (MutationObserver on the status). Falsified: yes (count-based dedupe fails it).
- **A2** `chats-filter.js` `onMarkRead` success calls `ui.flash("N chats marked read" /
  "1 chat marked read")`, the project's polite status toast. Test:
  `test_flow_chats_list_mark_read.py::test_success_announces_how_many_chats_were_marked_read`.
  Falsified: yes (flash removed).
- **A3** `.chats-filter-note:empty` is now `height: 0; overflow: hidden` with a negative top
  margin equal to the flex gap (no `display:none`), so the live region stays rendered with no
  layout gap. Test: `test_note_region_is_rendered_when_empty_without_a_layout_gap`.
  Falsified: yes (`display:none` fails it).
- **A4** The unchecked multi-menu box border uses the existing `--control-border` (3.45:1 dark,
  3.28:1 light on `--surface-elevated`; 3.64 and 3.45 on `--surface`); no new token. Pins:
  `test_list_control_pairs_pass_aa` (unchecked box pairs added, docstring updated) and
  `test_multi_menu_unchecked_box_consumes_the_gated_control_border`. Falsified: yes (the CSS
  test fails with `--border-strong`; the pair test pins the token values).
- **C1** `_chat_search.index_chat`: on a non-unusable failure, after the savepoint rollback the
  chat's old FTS range is erased (`_delete_range` on the old doc ids) before its docs row is
  deleted; an erasure failure is logged and left to the sweep, never masking the original.
  Test: `test_chat_search_erasure.py::test_a_failed_reindex_erases_the_chats_old_rows_in_the_same_transaction`.
  Falsified: yes (fix disabled, the test fails).
- **C2** The erasure AST guard also matches `DELETE FROM agents` (allowed: `SQLiteAgentStore.delete`
  and one schema.py migration; `SCHEMA_SITE_COUNT` 5 to 6); the synthetic can-fail test proves
  the pattern. Falsified: yes (pattern removed, the guard tests fail).
- Docs: `the_one/agents.md` (failure path), `SECURITY-MODEL.md`, `docs/ui-testid-registry.md`.
- Results: `THE_ONE_TEST_NETNS=1 make test-unit` 12942 passed, 15 skipped; `chats-list` lane 41
  passed; UI guard and token tests (455 incl. erasure) passed; `layout` and `contracts-controls`
  lanes: `layout` 132 passed, `contracts-controls` 1392 passed, 4 skipped.

### Behavior-test fix: Agent trigger overflow (step 17)

- **Fix (control library).** `App.ui.menu` `setTriggerCount` toggles `ui-menu-trigger--counted`
  on the trigger; `components.css` gives `.btn-icon.btn-sm.ui-menu-trigger--counted`
  `width: auto; min-width: 24px; padding: 0 var(--space-1); gap: var(--space-1)`. Height stays
  24 px, the focus ring follows the grown box, the square returns when the count clears.
- **Tests.** `test_ui_menu_multi_contract.py::test_icon_only_small_trigger_grows_to_hold_its_count_pill`
  (24x24 at rest and after clearing; counted: scrollWidth <= clientWidth, icon and pill inside
  the box) and the narrow layout test (agent chosen; `clipped` list of bar controls whose
  scrollWidth exceeds clientWidth must be empty), both Chromium and WebKit. Falsified: yes (rule
  renamed out; both fail in both engines).
- Docs: `docs/ui-control-inventory.md` Menu row.

---

## Flight Director Notes

- **2026-12-06, flight start.** ATC (the operator's authority per `CLAUDE.md`; the operator had
  delegated the flight to ATC up to the HAT flight) approved the design after both reviews and
  instructed: fly on a new branch off `main` (`af60ecfa`), start with `index-core`, open a draft
  PR early so the debrief lands in it, log the CI-image squawk. Branch
  `flight/02-search-and-filter`; flight set `in-flight` (from `planning`; the design reviews
  stood in for the `ready` gate).
- Phase file `.flightops/agent-crews/leg-execution.md` loaded: Developer Sonnet; Reviewer Haiku,
  or Sonnet for a security-sensitive diff (this flight's index erasure is one: Sonnet);
  Accessibility Reviewer Sonnet (UI legs 3-4).
- Squawk 0472 logged (routine): move the Concourse CI image to a SQLite 3.45+ base (DD3a).
- Design commit `2fad9d53` pushed; draft PR #417 opened at flight start (ATC's instruction), so
  the debrief lands in it.
- **Leg 1 `index-core` designed.** Risk tier: **high** (schema migration v61, a security
  surface: the operator's erasure requirement, and changes to every chat write and delete path
  with existing consumers). Developer design review spawned (Sonnet).
  - Leg-design refinement of DD3/DD6: `ensure_index` runs at the end of `ensure_schema` on
    every start instead of from Leg 2's backfill helper, so Leg 1 stands alone and every
    template-built test database has the index on a capable SQLite. Within DD12's
    acceptable variations (a few `schema.py` lines, in this leg's ceiling raise).
  - The packaged Windows and macOS SQLite versions: the last packaging runs' doctor artifacts
    have expired, and dispatching packaging workflows is an outward step. The new `chat
    search` doctor gate is hard in frozen builds, so a packaged build below 3.45 fails its own
    checks; the versions are recorded from the next packaging run (release or Flight 3's
    desktop build).
  - Design review (Developer, Sonnet): approve with changes; three high (a commit in the new
    module would fail the write-lock scan; the doctor gate-list pin; the Windows self-test
    count), medium and low items, all applied (leg "Design Review" section). No second cycle:
    each fix was specified exactly by the reviewer and none changed the approach. Decision
    recorded: marker messages (routine prompts, `proposal_event` approvals) are indexed,
    because the transcript shows them as user bubbles; the `chat search` gate goes last.
  - Leg set `ready`; Developer (Sonnet) spawned to implement.
- **Leg 1 landed** (Developer report, `[LAND:leg]`): unit tier 12875 passed, 0 failed, 15
  skipped (the usual count); erasure falsified on every path, the guard and secure-delete.
  Three deviations, all within the design, recorded in Leg Progress.
- **Leg 2 `search-route` designed.** Risk tier: **high** (a lifecycle change: a background task
  in the app lifespan; the index's completeness after upgrade, a freshness concern; a new
  route). Developer design review spawned (Sonnet). Decisions: the backfill extracts in a
  worker thread so a multi-MB decode never blocks the loop; a chat with no indexable text is
  tried once per run (it never gets a docs row); the full-scale timing is a developer script
  (`scripts/chat_search_timing.py`) recorded in the log, with a smaller unit-tier timing test.
  - Design review (Developer, Sonnet): approve with changes; two high (the shared app never runs
    the lifespan, so the lifespan criterion moved to the real `lifespan(app)`; every existing
    real-lifespan test now starts the task, so its lifecycle and a conftest clear are pinned),
    medium and low items, all applied (leg "Design Review" section). Notable changes: keyset
    paging replaces the tried-set (which could end a run early), the sweep moves into
    `_chat_search.py`, the snippet read is batched up front. No second cycle: each fix was
    specified by the reviewer and the approach is unchanged.
  - Leg set `ready`; Developer (Sonnet) spawned to implement.
- **Leg 2 landed** (`[LAND:leg]`): unit tier 12,907 passed, 15 skipped, 0 failed; route p95
  248 ms on 1,000 chats (47 MB), under the 300 ms target. The Developer flagged a full re-index
  save of an 88 KB chat at about 697 ms on the large index (Leg 1 measured 38 ms on a small
  one).
- **Finding: full re-index under `secure-delete` (FD probe, in this flight's path).** Probed on
  a copy of the timing database (`scratchpad/reindex-probe/`, venv SQLite 3.45.1). The delete is
  not the cost; re-inserting rows into a rowid range deleted earlier in the same transaction is:
  | Chat (rows) | delete then insert, same range | delete old then insert new range | insert new range then delete old |
  |---|---|---|---|
  | p90 (40) | 98 ms | 1 ms | 1.2 ms |
  | large (1,956) | 4,149 ms | 4,149 ms | 76.5 ms |
  | largest (2,898) | — | 10,787 ms | — |
  With `secure-delete` off, the same-range case is 1 ms (p90) and 58 ms (large). A full
  re-index (an edit, a shorter array, `/reset` excepted) holds the global write lock for that
  time, blocking every other write. Fix, the Flight Director's call (no design change: the
  erasure contract and the rowid scheme are unchanged): a full re-index takes a new `doc_id`
  (delete the old docs row, insert a new one; `AUTOINCREMENT` never reuses), inserts into the
  new range, and only then deletes the old range. Assigned to a Developer as a targeted fix
  under Leg 2 (both legs are landed and uncommitted; the flight-end review covers it), with a
  regression test on the write order and re-measured timings.
- **Leg 3 `list-controls` designed** (while the re-index fix runs; no shared files: the fix is in
  `db/_chat_search.py`, Leg 3 in `static/js/ui/`). Risk tier: **high** (shared-interface changes
  to `App.ui.button`, `menu`, `disclosure` and `listPane`, which have existing consumers;
  accessibility surface). Developer design review spawned (Sonnet). Implementation waits for
  the fix to land, so two Developers never run gates on the host at once.
  - Design review: approve with changes; five high, all applied with the Flight Director's
    answers (leg "Design Review" section). Key calls: the pressed style is opt-in
    (`btn-toggle`), so the agent drawer toggle is untouched; the Unread toggle is a labelled
    small button with a new `dot` icon; `setLabel(btn, text, ariaLabel)` throws when the name
    would not contain the visible text, a deliberate departure from DD9's two-argument form,
    and the mockup's Mark read name ("Mark the N unread chats shown as read") is not used
    because it fails label-in-name. No second cycle (fixes specified by the reviewer, approach
    unchanged). Leg set `ready`.
- **INCIDENT (2026-12-06, about 10:40): the production data directory was written.** The
  re-index-fix Developer's ad-hoc profiling wrappers (`scratchpad/prof.py` runs prof2-prof4)
  imported `the_one.db.repositories` at module top, which loaded `settings` before the timing
  script set `THE_ONE_DATA_DIR`; `init_db()` and the script's `repo.create` calls then ran
  against the default data directory's database (`~/.local/share/the-one`; no server, no
  port). Likely effects,
  per the Developer: the v61 migration and the `chat_search_*` tables, and test chats with ids
  `timing-NNNN` and `typical`. The Developer stopped and reported it ([BLOCKED]). At 10:55 the
  Flight Director found the three `prof.py` processes (PIDs 830777, 830811, 831053) still
  running with that database open, confirmed each by `/proc/<pid>/cmdline` and its open fds,
  and stopped them with SIGTERM; nothing holds the file now (last write 10:40:04, WAL empty).
  Nothing in that directory has been read, cleaned or changed since; the operator decides the
  cleanup. Main's `ensure_schema` skips every block for a version above 60, so the operator's
  app on `main` starts normally on it. Root cause: the safety check in
  `scripts/chat_search_timing.py` validates its `--dir` argument, not the directory `settings`
  actually resolved, so an importer that loads `settings` first bypasses it. Hardening (this
  flight): the script refuses to run unless `settings.data_dir` resolves inside its scratch
  directory after import, and the crew spawn prompts forbid importing `the_one` before the data
  directory is set.
  - **Resolution (11:54).** With the operator's approval the Flight Director inspected the
    database read-only: 1,001 test chats (`timing-0000`..`timing-0999`, `typical`, no agent), v61
    and the `chat_search_*` tables (13 of the 14 dev chats indexed); nothing else stamped today.
    The operator then clarified that **all their real chats are in the Windows desktop app**
    (its Windows data directory, never touched), and that the Linux default
    directory is a disposable dev instance. Cleaned with plain SQL (no `the_one` import): the
    1,001 test chats deleted by exact id pattern, `chat_search_fts` and `chat_search_docs`
    dropped, the v61 row deleted, `VACUUM`; after: 14 chats, version 60, no `chat_search`
    objects, `integrity_check` ok, file 8.3 MB (was 128.6 MB). The safety rule (never the
    default data directory, never 8484/8485) still stands for crew; the hardening above still
    lands in this flight.
- **Correction to the FD re-index finding.** The Flight Director's probes ended in `ROLLBACK`,
  so they never measured FTS5's flush at savepoint `RELEASE` / commit; the reorder did not
  change the save time (about 700 ms for an 88 KB chat on the 47 MB index). The reorder is kept
  (harmless, tested); the re-index cost is an open decision.
- **Erasure cost, measured with the commit** (FD probes `reindex-probe/probe5-7.py` on a copy of
  the 1,000-chat, 47 MB timing database; venv SQLite 3.45.1; plain `sqlite3`, no `the_one`
  import). FTS5 `secure-delete` makes every removal from the index expensive, whichever order:
  | Operation (with commit) | secure-delete on | off |
  |---|---|---|
  | forget a median chat (20 rows) | 113 ms | 2.3 ms |
  | forget a large chat (1,956 rows, ~900 KB) | 4,206 ms | 50 ms |
  | full re-index, median chat | 115-120 ms | 1-1.5 ms |
  | full re-index, large chat | 4,133-4,373 ms | 115-123 ms |
  | append 2 messages | 2.0 ms | 1.9 ms |
  After an FTS5 `optimize` (558 ms on this index), with the connection's `PRAGMA
  secure_delete=ON`: forget median 28.5 ms, large 1,190 ms (about 4x cheaper). The cost lands
  inside the global write lock; `delete_older_than` (the retention sweep) and
  `delete_all_for_agent` remove many chats in one transaction, so their hold time is the sum.
  The app already runs `PRAGMA secure_delete=ON` and `SECURITY-MODEL.md` promises deleted
  content is scrubbed from the database files, so turning FTS5 `secure-delete` off would break
  an existing promise. Decision taken to the operator (present in the session).
- **Operator decision: keep instant erasure, cut the cost** (options offered: this; erase on a
  schedule; keep as built). New leg `05-erasure-cost` (numbered by creation, flown before Leg
  3's implementation): chunked bulk deletes (retention sweep, agent's chats, agent delete),
  a background FTS5 incremental merge after the start-up task and after a purge sweep, the
  timing script's settings check, and measurements at 1x and 10x. Risk tier: **high**
  (security-sensitive erasure paths, lifecycle). Developer design review spawned (Sonnet).
  Every crew spawn from here carries the incident's rule: no `the_one` import before
  `THE_ONE_DATA_DIR` points at scratch.
  - Design review: approve with changes; two high (a fixed row budget would still hold the lock
    for seconds, so chunks are time-based; chunking broke eviction on partial failure, so
    committed ids reach the callers), seven medium, three low, all applied (leg "Design
    Review"). Flight Director answers: time-based chunks; evict partial ids; an `optimize`
    holding the lock over 250 ms at 10x is [BLOCKED], not shipped. No second cycle. Leg set
    `ready`; Developer (Sonnet) spawned.
- **Leg 5 landed** (`[LAND:leg]`; numbers in Leg Progress). Safety: no default-directory,
  8484/8485 or `/mnt/c` access; the default database's mtime unchanged (11:54). Chunking,
  partial-id eviction, the merge task (`usermerge` 2) and the script check work and were
  falsified. Targets at 10x missed: after the merge a median chat's forget alone is 285 ms,
  sweep chunks of 2+ chats peak at 873 ms, a 3.6 MB chat is 3.4-5.5 s; search route p95 is
  1,548 ms at 10x (240 ms at 1x). Deviations: the agent delete is no longer all-or-nothing
  (Sortie 20's test rewritten to the new contract, SECURITY-MODEL corrected), a predicted-cost
  guard in the chunk loop, the corpus built unindexed, `api.py` ceiling 5040 -> 5048. Meeting
  about 250 ms per hold at 10x needs a different erasure design; taken to the operator, with
  the operator's real chat count as the deciding input.
- **Operator decision: keep what is built.** The operator's real data (Windows desktop app) is
  hundreds of chats, mostly one or two replies: well under the 1x corpus, where every target is
  met. The 10x misses (erasure holds, search p95 1.5 s) are recorded for the debrief as a
  scale limit with its candidate fix (deferred bounded erasure; search at 10,000 chats), not
  work for this flight. Next: Leg 3 `list-controls` implementation.
- **Leg 3 landed** (`[LAND:leg]`): unit tier 12,940 passed, 15 skipped; one full `--parallel 3`
  run of all 26 lanes passed (3,049 s) except one existing disclosure contract pin (updated to
  the note's third `aria-labelledby` id, the leg's design) and the known gleepglorp fill
  provider flake (passed alone; Flight 1 debrief's squawk). Lanes over budget under a loaded
  host (1-minute load about 28 from other sessions at 15:40): providers, shared,
  contracts-widget-lifecycle; re-budgets wait for the quiet-host gate (squawk 0470 rule).
- **Leg 4 `search-panel` designed.** Risk tier: **high** (a new data action, Mark read on a
  computed set; the per-visit lifecycle; changes to the shared Chats list module and the
  guide). Developer design review spawned (Sonnet).
  - Design review: approve with changes; three high (no per-item `data-value` on menu items;
    the 1,000-chat seed must go through `app_restartable` and a restart, since rows written
    after start-up are never backfilled; Mark read must use `aria-disabled`, not `disabled`),
    six medium, four low, all applied (leg "Design Review"). Flight Director calls: tests
    select agent items by name; the viewed chat follows the dot rule for Unread and Mark read
    (the rail badge keeps Flight 1's rule; a one-row difference until the server's mark lands);
    a "Searching message text…" empty state while a search is pending; the guide edit needs
    no eval (not platform prompt text) but stays under its 600-word cap. No second cycle. Leg
    set `ready`; Developer (Sonnet) spawned.
- **Leg 4 landed** (`[LAND:leg]`): 1,000-chat browser timing p95 232 ms (n=20, bar 1 s); unit
  tier 12,940 passed, 15 skipped; the gate lanes passed after one existing pin (no input in the
  pane) moved to the panel's design. All five legs landed. Phase 2d: flight-end Reviewer
  (**Sonnet**: the diff touches a security-sensitive surface, the erasure of deleted chat
  text and its paths) and the Accessibility Reviewer (Sonnet), spawned in parallel; only the
  Reviewer runs the unit tier, and neither runs full browser lanes concurrently.
- **Accessibility review**: issues, 1 blocking, 4 non-blocking (static review). Blocking (WCAG
  4.1.3): `list-pane.js` `announce()` dedupes on the shown count, so "Searching message text…"
  (0) followed by "No chats match." (0) never announces the outcome; dedupe on the announced
  text. Non-blocking, Flight Director calls: (2) Mark read success is silent — fix, a polite
  "N chats marked read"; (3) the note's `role="status"` is `display:none` when empty, so it may
  not announce — fix, keep the region rendered; (4) the unchecked menu checkbox border
  (`--border-strong`) is under 3:1 — fix with a 3:1 token and pin it (1.4.11 clean pass); (5) no
  search landmark — not taken (the panel mixes search with filters and Mark read; a `search`
  landmark around all of it would mislabel it; not an AA failure). Fixes go to one Developer
  with the code review's findings.
- **Code review** (Sonnet): `[HANDOFF:confirmed]`, no blocking issues. Every chat delete or
  rewrite path verified to forget or re-index in the same transaction; guard test, eviction,
  route and timing-script safety verified. Unit tier 12,939 passed, 15 skipped, 1 failed
  (`test_session_tools.py::test_end_to_end_real_pty_round_trip`, passed alone; untouched code,
  run beside the other reviewer: load flake, accepted). Non-blocking, Flight Director calls:
  (1) a failed non-unusable re-index rolls back and drops the docs row but leaves the chat's
  old FTS rows until the next start-up sweep — **fix** (it is the operator's erasure
  requirement, in its failure case): forget the chat's old range in that branch, tolerating
  its own failure; (2) the guard test does not cover `DELETE FROM agents` (cascades to chats)
  — **fix**: add it, allowing `SQLiteAgentStore.delete` and the migrations; (3) the 10x scale
  limits and (4) lane re-budgets go to the debrief and the gate. One fix Developer (Sonnet)
  spawned for these two and accessibility items 1-4.
- **Second-pass review** (Sonnet, scoped to the six fixes): `[HANDOFF:confirmed]`. One
  optional note not taken: the empty note region's negative margin is coupled to the body's
  gap token (same token and fallback, both in `chat.css`); `.visually-hidden` while empty
  would decouple it. Review cycle 2 of 3. Commit Developer spawned: one commit, leg statuses
  `completed`.
- **Committed** `fdd4c405` (71 files), pushed; PR #417 body updated (five legs checked,
  verification, reviewer notes). Flight status stays `in-flight` until the behavior test.
- **Quiet-host gate** started 16:51 (1-minute load 0.89, no other test process):
  `make gate` (unit tier, then `--parallel 3`) with `THE_ONE_TEST_NETNS=1`,
  `THE_ONE_REQUIRE_WEBKIT=1`, `TEST_TIMEOUT=3600`. Its lane times feed the re-budgets
  (squawk 0470 rule). The behavior test runs after it, not beside it.
  - Result: unit tier 12,942 passed, 15 skipped (160 s). The browser run was SIGKILLed at its
    3,600 s bound (rc 137) with 16 of 26 lanes finished, **all 16 passed**: routing 786 s,
    agents 787, layout 832, library 563, chats 578, agent-tabs 848, chats-list 222,
    chats-transcript 659, contracts-controls 938, settings 699, gleepglorp-kinds 678, mcp 502,
    knowledge 380, providers 523, shared 662, mcp-connection 590. Ten lanes never ran.
  - **Not a quiet-host reading**: another project's Docker release self-test loaded the host
    during the run (1-minute load 31 at the end). No re-budget is taken from it; `chats-list`
    at 222 s under load sits inside its provisional 480 s. Squawk 0470's re-budget stays open
    for a quiet host (debrief item).
  - The ten unrun lanes (contracts-widget-lifecycle, contracts-overlay, contracts-widget,
    contracts-chat, chats-widgets, gleepglorp-chat, gleepglorp-fill, connectors,
    agent-routines, settings-tools) run now, three at a time, for pass/fail only.
  - **All ten passed** (17:56-18:10, load falling from 29 to 5): contracts-widget-lifecycle
    113, contracts-widget 156 (2 skipped), contracts-chat 358, contracts-overlay 724 (1
    skipped), chats-widgets 32, gleepglorp-fill 45 (the known flake did not recur),
    gleepglorp-chat 84, connectors 49, agent-routines 84, settings-tools 174. **All 26 lanes
    and the unit tier pass at `fdd4c405`.** Next: behavior test `chats-search-filter`.
- **Behavior test `chats-search-filter`** (run 2026-12-07-00-11-08, live mode, cold cache,
  scratch instance on 8492): steps 1-16 PASS, including the operator's requirement (steps 15
  and 16: a deleted chat and a retention-expired chat leave the index, the Validator's own
  read-only database check agreeing). **Step 17 FAIL**: the Agent filter button is a fixed
  24 px icon button, and with an agent chosen its count pill overflows it (content 29 px in a
  22 px box), clipping the icon against A–Z; present at every width, caught at 624x321. The
  narrow layout test compared outer boxes only, so it missed this. Flight Director call: fix
  in the control library (the trigger grows to hold its pill), tighten the contract and layout
  tests, re-review, commit separately, then re-run step 17 on the live instance after a reload
  (rerun-checkpoint) before step 18. Also a spec gap at step 17: one rail Chats click from
  Settings at 624 px opens the remembered chat; a second click shows the list (documented in
  the guide); the Orchestrator authorized the extra click.
  - Fix (Developer, Sonnet): `setTriggerCount` toggles `ui-menu-trigger--counted`; the trigger
    grows to hold icon and pill. Scoped review (Haiku): one blocking item (a test line failing
    `ruff format --check`) and two taken suggestions (generalize the rule to every icon-only
    trigger size; list the class in the inventory row); applied by the same Developer.
  - **Step 17 rerun PASS** on the live instance after a reload (Agent button 45 px, content fits;
    no wrap, overlap or overflow). Step 18 PASS. **Run result: 18/18 pass**, run log
    `tests/behavior/chats-search-filter/runs/2026-12-07-00-11-08.md`; spec updated with the run's
    notes (the second rail click, arm-then-confirm delete, per-trigram vocabulary wording, the
    old-doc-id range query, ISO `find` timestamps with a positive control).
  - Orchestrator error caught by the Validator: the first default-data-directory check used a
    `find -newermt` timestamp this host's `find` rejects, with stderr discarded, so it printed
    nothing and would have passed whatever happened (the squawk 0084 class). Re-run in ISO form
    with a positive control: nothing changed. Debrief item.
  - Review items applied (the generalized rule covers both icon trigger sizes, falsified on the
    default size); the reviewer's confirm was conditional on the lint fix, which landed, so no
    second review pass. **Lint escape found**: `ruff format --check` (the CI command) flags two
    files already in `fdd4c405` (`test_flow_chats_list_search.py`, `test_design_tokens_a11y.py`),
    so the flight commit passed a pre-commit hook that did not cover them (or was not installed);
    a push to `main` would fail CI lint. Formatted in the follow-up commit; debrief item. Commit
    Developer spawned: lint, unit tier, `contracts-controls` and `chats-list`, then one commit.
  - Committed `22a20de8` (10 files) and pushed: unit tier 12,942 passed, 15 skipped;
    contracts-controls 1,392 passed, 4 skipped; chats-list 41 passed; `ruff format --check` and
    `ruff check` clean over the CI paths. The pre-commit hook is **not installed** on this host
    (`.git/hooks/pre-commit` absent), which is how two unformatted files reached `fdd4c405`;
    debrief item (CLAUDE.md asks for `pre-commit install` once).
- **Flight landed** (`[COMPLETE:flight]`): all five legs `completed`, the behavior test passed
  18/18, all 26 lanes and the unit tier pass. Flight status `landed`; checked off in the mission.
  PR #417 stays draft until the debrief joins it. Docs check: `the_one/agents.md`,
  `SECURITY-MODEL.md`, `docs/ui-control-inventory.md`, `docs/ui-testid-registry.md`, the app
  guide and CLAUDE.md's skip-count clause were updated by the legs; no new command, endpoint or
  setting is missing from them (the one new route, `GET /api/chat/search`, is in agents.md;
  naming it in SECURITY-MODEL.md is squawk 0474;
  SECURITY-MODEL.md covers the index's erasure at line ~465 and the route sits behind the
  standard credential gate without being named there).
- **Debrief** (`flight-debrief.md`): Developer and Architect interviews (Sonnet). The Developer
  ran the unit tier (12,942 passed, 15 skipped) and was ended by hand-back enforcement while
  waiting for a quiet host, so the Flight Director ran the browser tier from a background
  command that waited for load below 1.0: `PARALLEL_RESULT rc=0 total=2972s lanes=26
  failed=-`, a quiet-host reading (load 0.82 at start, no other test process). No human
  interview (the log records the operator's decisions). Squawks 0473-0476 logged on the
  operator's approval; flight marked `completed` on the operator's approval.
