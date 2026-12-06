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

*(No legs started.)*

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
