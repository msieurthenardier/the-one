# Leg: index-core

**Status**: completed
**Flight**: [Search and filter the Chats list](../flight.md)

## Objective

Give the server a search index of every chat's user and assistant text that is written in the
same transaction as each save, erased in the same transaction as every delete or clear, and
queried by one function, with no visible UI and no route yet.

## Context

- Flight design decisions this leg implements: DD2 (what is indexed), DD3 (the index shape),
  DD3a (the 3.45 floor, the doctor gate, `requires_chat_search`), DD4 (indexing on save), DD5
  (erasure on every delete path, the guard test, the erasure checks), DD7 (the query rules,
  as a function), DD12 (modules and sizes). DD6 (backfill, startup sweep) and the route are
  Leg 2 (`search-route`).
- **Leg-design refinement of DD3 (recorded in the flight log):** `ensure_index` runs at the end
  of `ensure_schema` (`db/schema.py`), on every start, not from Leg 2's backfill helper. It is
  idempotent (create only when missing and capable). Two reasons: this leg is then complete on
  its own (saves index from the first start), and every test database built from the session
  template (`tests/_schema_template.py`, which calls `ensure_schema`) has the FTS table on a
  capable SQLite, so tests need no extra setup. It costs a few lines in `schema.py`, within this
  leg's ceiling raise.
- The operator's requirement (2026-12-06): a chat that is deleted or expires must be deleted
  from the index too. This leg is where that is built and proven.
- Planning probe (flight log): per-message trigram queries p95 at most 65 ms on 1,000 chats;
  full re-index of a typical chat about 21 ms. Both design reviews probed on 3.45.1:
  `secure-delete` persists in `_config` and erases trigrams from `_data`; a raw byte search is
  unsound (prefix compression); a `SAVEPOINT` opened first starts and, on `RELEASE`, commits the
  transaction under the project's aiosqlite setup.

## Inputs

- `main` at `af60ecfa` plus the design commit on `flight/02-search-and-filter`.
- `the_one/db/_write_lock.py::write_transaction` — no explicit `BEGIN`; the first DML opens the
  transaction; commit on clean exit, rollback on any exception; not re-entrant (a nested
  `write_transaction` in the same task raises).
- `the_one/db/repositories.py`:
  - `ChatSessionRepository.create` — one `INSERT INTO chat_sessions` inside `write_transaction`.
  - `ChatSessionRepository.update` — `SELECT 1` existence check, then inside
    `write_transaction` `"UPDATE chat_sessions SET title=?, messages=?, updated_at=? WHERE id=?"`.
  - `ChatSessionRepository.delete`, `delete_all_for_agent`, `delete_older_than` (ids selected
    before its transaction), `purge_messages` (`"UPDATE chat_sessions SET messages='[]',
    read_seq=reply_seq, updated_at=?"`) — each deletes `gleepglorp_proposals` and
    `gleepglorp_fills` first inside its transaction.
  - `SQLiteAgentStore.delete` — inside `write_transaction`: selects the chat ids, deletes
    proposals and fills, `DELETE FROM chat_sessions WHERE agent_name = ?`, then the agent.
- `the_one/db/schema.py` — `CURRENT_VERSION = 60`; the v60 block ends `ensure_schema`'s
  migration chain; 3467 lines at its 3467 ceiling.
- `the_one/db/codec.py` — `encode_messages` (`json.dumps`), `message_to_dict` (user content may
  be a list of `{"type":"text"}` / `{"type":"image"}` blocks), `messages_to_ui_events` (which
  messages the transcript shows as user and assistant text).
- `the_one/diagnostics.py` — `_probe_fts5` (unconditional, pinned by `tests/test_doctor.py`,
  must not mention `is_frozen`), the `gates` list in `run_doctor`, other hybrid gates using
  `is_frozen()`; 1364 lines at its 1364 ceiling.
- `packaging/windows/build.ps1::Get-DoctorNeedles` and the needle loop near line 365;
  `tests/test_windows_build_recipe.py::test_build_ps1_doctor_needles_are_by_name`;
  `packaging/linux/checks/score.py::score_doctor` (fails on any FAIL gate);
  `packaging/macos/checks.sh` (greps specific gate lines).
- `the_one/db/connection.py` — `PRAGMA secure_delete=ON`; `init_db` calls `ensure_schema`.
- `SECURITY-MODEL.md` — "Deleting an agent deletes its chats, and the deleted content is
  scrubbed (sortie 20)" (near line 443).

## Outputs

- `the_one/db/_chat_search.py` (new; split into a second private module if it nears 800 lines):
  - `chat_search_capable()` — whether this SQLite has `trigram`, `remove_diacritics 1` and FTS5
    `secure-delete` (an in-memory probe), with a detail string; shared by `ensure_index` and
    the doctor gate.
  - `migrate_v61(conn)` — creates `chat_search_docs` (DD3, no `stale` column).
  - `ensure_index(conn)` — executes the DDL creating `chat_search_fts` with
    `tokenize='trigram remove_diacritics 1'` and the `secure-delete` = 1 insert, when missing
    and capable; otherwise records the index as unavailable for this connection. It never calls
    `.commit()` or `.rollback()`: `tests/test_db_write_lock.py` allows those only in
    `db/_write_lock.py` and `db/schema.py`, so the commit is at its call site in `schema.py`.
    `index_chat` and `forget_chats` likewise use only `conn.execute("SAVEPOINT …" / "ROLLBACK
    TO …" / "RELEASE …")`.
  - `extract_texts(messages_json) -> list[tuple[int, str]]` — DD2: `(position, text)` for each
    indexed message; whitespace collapsed; never raises. The rule, pinned to
    `messages_to_ui_events`: every `user` message (string content, or its `text` blocks; image
    blocks skipped) and every `assistant` message with non-empty string content is indexed,
    including messages carrying marker fields (routine prompts, `proposal_event` approvals,
    `visibility`), because the transcript shows them as user and assistant bubbles; `system`
    and `tool` messages, tool calls, tool results and thinking are not.
  - `index_chat(conn, session_id, extracted)` — DD4: append path or full index, inside a
    savepoint, with the failure rules. Called inside the caller's transaction, after the chat
    statement; never opens `write_transaction` itself.
  - `forget_chats(conn, where_sql, params)` — DD5: deletes the selected chats' FTS rowid
    ranges and docs rows. Called inside the caller's transaction, before the chat statement.
    `where_sql` is only ever a module-constant literal at the six call sites, never user text;
    values go in `params`.
  - `search(conn, query) -> SearchResult` — DD7: `available` and up to 5,000 `(id, snippet)`
    joined through `chat_search_docs` to `chat_sessions`, ordered by the chat's `updated_at`.
  - Per-connection state (available / turned off), so one test's broken database never turns
    the index off for another; a reset helper for tests.
- `the_one/db/schema.py` — `CURRENT_VERSION = 61`; a v61 block calling `migrate_v61`; an
  unconditional `await _chat_search.ensure_index(conn)` plus `await conn.commit()` at the end of
  `ensure_schema`, outside every `version < N` block (so a dropped or never-created FTS table
  is created on a later start at version 61). At most 12 lines added.
- `the_one/db/repositories.py` — `create` and `update` extract before `write_transaction` and
  call `index_chat` after the chat statement (`update` only when its `UPDATE` changed one row);
  every delete and clear path calls `forget_chats` before its chat statement.
- `the_one/diagnostics.py` — a new gate `chat search` (name exactly `chat search`), appended
  **last** in `run_doctor`'s `gates` list (after `chart images`): OK when capable, with an ASCII
  detail that does not contain the word "skipped" (`packaging/linux/checks/score.py::
  score_doctor` fails a gate whose detail says "skipped"); when not capable, FAIL in a frozen
  build and OK with a "skipped" detail otherwise. `_probe_fts5` unchanged.
  `tests/test_doctor.py::test_gates_list_has_thirteen_names_ending_with_chart_images` (pins the
  exact ordered gate list) is renamed `…_fourteen_names_ending_with_chat_search` and gains the
  name.
- `packaging/windows/build.ps1` — `'chat search: OK'` added to `Get-DoctorNeedles`, to the
  self-test's literal list near line 365, and its count assertion (`$needles.Count -eq 10`,
  "ten doctor needles") moved to 11; `tests/test_windows_build_recipe.py::
  test_build_ps1_doctor_needles_are_by_name` updated; `packaging/windows/README.md`'s gate list
  gains it. `scripts/windows_test_copy.py::NEEDLES` is deliberately unchanged (already a subset
  of the build's needles; its `tests/test_windows_test_copy.py` count stays). `packaging/macos/
  checks.sh` needs no change (it feeds `score_doctor` and greps specific lines).
- `tests/test_python_module_size.py` — `ALLOWANCE` ceilings for `db/schema.py` and
  `diagnostics.py` raised by exactly the lines added, each with a one-line reason naming
  Mission 38 Flight 2; `db/repositories.py` stays under its 4170 ceiling.
- Every version pin moved to 61: about 9 `assert CURRENT_VERSION == 60` and about 22 `[0] == 60`
  / `MAX(version) == 60` in `tests/test_db_migration.py`, and `tests/test_gleepglorp_fill_store.py`
  (`CURRENT_VERSION == 60`). The v60 test class (around `tests/test_db_migration.py` 7858-7906)
  keeps its restamp-v60 logic; only its current-version assertions move.
  `tests/test_schema.py` and `tests/test_schema_template.py` use `CURRENT_VERSION` symbolically.
- A shared test helper `requires_chat_search` (a `pytest.mark.skipif` on
  `chat_search_capable()`, reason naming SQLite 3.45), importable from unit and browser tests.
- New unit tests (`tests/test_chat_search_*.py`), listed under Acceptance Criteria.
- Docs: `the_one/agents.md` — a "Chat search index (M38 F2)" section: what is indexed, the
  tables and rowid scheme, the 3.45 floor, indexing on save, the delete rule and the
  `forget_chats` helper, the guard test, the doctor gate, `requires_chat_search`.
  `SECURITY-MODEL.md` — the scrub statement extended to the search index (DD5, with its WAL
  scope). `CLAUDE.md` — one clause on the expected skip count: index tests skip on SQLite
  below 3.45 (CI), not on this host.

## Acceptance Criteria

- [ ] **Schema.** `CURRENT_VERSION == 61`. On a database at v60 with chats, `ensure_schema`
  adds `chat_search_docs` (empty), leaves every chat row unchanged, and on a capable SQLite
  creates `chat_search_fts` with `secure-delete` = 1 in `chat_search_fts_config`. Running
  `ensure_schema` again changes nothing. On a non-capable SQLite (simulated by forcing
  `chat_search_capable()` false) no FTS table is created, and a later run with a capable SQLite
  creates it; so does a later run on a database at v61 whose FTS table was dropped.
- [ ] **Extraction** (DD2), per the rule in Outputs: user string content and user `text`
  blocks, assistant non-empty `content`, marker messages included; not system, tool, tool
  calls, tool results, thinking, images or metadata; whitespace runs collapsed; empty text
  skipped; positions are indexes in the `messages` array; malformed JSON or unexpected shapes
  yield no text and never raise. A test feeds the same fixtures (including a routine prompt, a
  `proposal_event` message and an image-only user message) to `extract_texts` and
  `messages_to_ui_events` and asserts the indexed positions equal the positions the transcript
  shows as user or assistant text with any non-image text (compare positions, not text:
  `content_to_text` renders images as "[image]").
- [ ] **Indexing on save** (DD4):
  - `create` and `update` index the chat in the same transaction; `search` finds it.
  - An append (a longer array whose prefix matches the digest) inserts only the new messages
    (asserted by counting FTS rows written, or by instrumenting the insert).
  - An edit, a shorter array, and a chat with no docs row each do a full index, which first
    clears the doc's rowid range.
  - A save whose extraction has no indexed message (`/reset`'s `[system]`, an all-tool chat)
    clears the doc's rowid range and deletes its docs row (forget semantics) rather than
    upserting an empty docs row; the next save takes the no-docs-row full-index path.
  - `update` whose `UPDATE` changed 0 rows (the chat was deleted after the existence check)
    writes no index rows and no docs row.
  - Extraction runs before `write_transaction` is entered.
- [ ] **Failure isolation** (DD4):
  - An index error with the outer transaction still open rolls back the savepoint, deletes the
    chat's docs row, and the chat's save commits (the new title and messages are stored).
  - An error that ended the outer transaction is re-raised (simulated) and is not swallowed;
    `in_transaction` is checked before `ROLLBACK TO`.
  - An unusable-class error (`SQLITE_CORRUPT`, "no such tokenizer", "invalid fts5 file
    format", "no such table") turns the index off for that connection: later saves skip the
    index and delete the chat's docs row; `search` reports `available = False`. Any other error
    affects only that chat.
- [ ] **Erasure on every path** (DD5). For each of `ChatSessionRepository.delete`,
  `delete_all_for_agent`, `delete_older_than`, `purge_messages`, `update` with `/reset`'s
  `[system]`, and `SQLiteAgentStore.delete`: after indexing a chat that holds a word found
  nowhere else, running the path leaves no `chat_search_docs` row for it, no FTS row in its
  rowid range, no instance of the word in `fts5vocab(main, chat_search_fts, instance)` (a
  `temp` vocab table), no `chat_search_fts_content` row containing it, and `search` returns
  nothing for it. Other chats' index rows are untouched. In the five delete paths and
  `purge_messages`, `forget_chats` runs before the chat statement with that statement's own
  condition; the `/reset` path erases through `index_chat`'s no-indexed-message rule, after its
  `UPDATE`.
- [ ] **Unusable index never blocks a delete.** With the index turned off or its table broken,
  each delete path still deletes the chat and removes its docs row.
- [ ] **Physical erasure** (one controlled test, on a small corpus built for it): a distinctive
  word's trigrams are present in the `chat_search_fts_data` bytes before the delete and absent
  after. The same steps on a table without `secure-delete` must leave them present; that
  control is what keeps the test from passing vacuously (if the control does not find them,
  the test fails as invalid, not as a pass).
- [ ] **Guard test** (DD5): scans `the_one/**/*.py` for SQL that removes or rewrites
  `chat_sessions` rows or their `messages` (`DELETE FROM chat_sessions`, an `UPDATE
  chat_sessions` whose `SET` list matches `messages\s*=`, `INSERT OR REPLACE` / `REPLACE INTO`
  `chat_sessions`, `ON CONFLICT … DO UPDATE` setting `messages`, `DROP TABLE chat_sessions`).
  Each site is attributed to its enclosing function, or to `<module>` for a module-level string.
  Allowed: the six runtime paths (`SQLiteAgentStore.delete`, `ChatSessionRepository.update`,
  `delete`, `delete_all_for_agent`, `delete_older_than`, `purge_messages`) and, in
  `db/schema.py` only, `<module>` (the `DROP TABLE chat_sessions` table-rebuild strings) and
  `ensure_schema` (the v53 and v57 deletes). Because `ensure_schema` is one large function, the
  test also pins the exact count of matching sites in `schema.py`, so a new site there fails
  until it is reviewed. A synthetic new path in a fixture string makes the scan fail (the test
  proves it can fail).
- [ ] **Search function** (DD7): phrase quoting (a query with `"`, `*`, `-`, `NEAR`, `:` and
  `(` is matched literally); case and accent folding ("CAFE" finds "café"); substring ("orbla"
  finds "zorblax"); whitespace collapsed ("quimbleton ferry" finds "quimbleton\nferry"); under 3
  characters returns no message results; over 200 characters raises a clear `ValueError` the
  route will map to 422; one result per chat from its highest matching position; the snippet is
  one line, at most 120 characters, contains the match, uses "…" where cut, and has no markup;
  ordered by `chat_sessions.updated_at` descending; capped at 5,000; a docs row or FTS row whose
  chat no longer exists never appears.
- [ ] **Doctor.** `the-one doctor` prints `chat search: OK — …` as its last gate line on this
  host (3.45.1), with an ASCII detail without "skipped" (asserted with
  `detail.encode("ascii")`, as the chart-images tests do). With `chat_search_capable()` forced
  false: `chat search: OK` with a skipped detail unfrozen, and `chat search: FAIL` with `RESULT:
  FAIL` when `is_frozen()` is forced true. `fts5: OK` and every other `tests/test_doctor.py`
  assertion still pass; the renamed gate-list test passes. The Windows needle test passes with
  the new needle and count.
- [ ] **Markers.** `requires_chat_search` skips with a reason naming SQLite 3.45 when
  `chat_search_capable()` is false (proved by a test that forces it), and every index test in
  this leg carries it.
- [ ] **Gates.** `THE_ONE_TEST_NETNS=1 make test-unit` passes with the usual skip count on this
  host (no new skips); `ruff check` and `ruff format --check` clean on the four trees;
  `tests/test_python_module_size.py` passes with the raised ceilings and their reasons.
- [ ] **Docs.** The agents.md section, the `SECURITY-MODEL.md` extension and the `CLAUDE.md`
  skip clause exist and match what shipped.

## Verification Steps

- `THE_ONE_TEST_NETNS=1 .venv/bin/python -m pytest tests/test_chat_search_*.py -x --timeout 300 -q`
- `THE_ONE_TEST_NETNS=1 make test-unit` (full unit tier; report pass, fail and skip counts with
  `-rs` for any skip that is new).
- `.venv/bin/the-one doctor | grep -E "chat search|fts5|RESULT"` (no instance is started; doctor
  probes in memory).
- `ruff check the_one/ tests/ scripts/ evals/` and `ruff format --check the_one/ tests/ scripts/
  evals/`.
- `grep -rnE "CURRENT_VERSION == 60|\[0\] == 60|MAX\(version\).*== 60" tests/` returns nothing.
- Read the guard test's allowlist and confirm each entry names a real function or `<module>`.
- Run explicitly, since they snapshot every table and now see the FTS shadow tables:
  `tests/test_schema_template.py` and `tests/test_gleepglorp_proposals_tool.py`; also
  `tests/test_db_write_lock.py`, `tests/test_doctor.py`, `tests/test_windows_build_recipe.py`,
  `tests/test_db_migration.py`, `tests/test_python_module_size.py`.

## Implementation Guidance

1. **Capability probe first.** In an in-memory connection: create a trigram table with
   `remove_diacritics 1`, run the `secure-delete` config insert, insert and `MATCH` one row.
   Any exception means not capable; the detail names the SQLite version and what failed.
2. **v61 and `ensure_index`.** `migrate_v61` creates `chat_search_docs` with `CREATE TABLE IF
   NOT EXISTS`. The v61 block in `schema.py` follows the v60 block's pattern (call, `INSERT OR
   IGNORE INTO schema_version`, commit, `version = 61`). After the chain, unconditionally,
   `await _chat_search.ensure_index(conn)` then `await conn.commit()` in `schema.py`;
   `ensure_index` executes the DDL and the `secure-delete` insert only if `chat_search_fts` is
   absent from `sqlite_master` and the probe passes, and never commits itself. Do not add a
   trigger.
3. **Extraction.** Decode with `json.loads` (not the codec's model decode). Follow
   `messages_to_ui_events` for which user and assistant messages the transcript shows as text;
   mirror its rule in plain dict logic and test the two against the same fixtures so they
   cannot drift. Collapse whitespace with one regex.
4. **Digest.** A hash (e.g. `hashlib.blake2b`) over the extracted `(position, text)` pairs up to
   `indexed_count`; store hex. Append path: the stored digest equals the digest of the new
   extraction's first `indexed_count` messages *by position*, where `indexed_count` counts
   messages in the array, not extracted texts, so a trailing tool message is still covered.
5. **`index_chat` order** inside the caller's transaction:
   `SAVEPOINT chat_search` → (full: delete the doc's rowid range) → insert rows → upsert the
   docs row → `RELEASE`. On exception: if `not conn.in_transaction`, re-raise; else `ROLLBACK
   TO chat_search; RELEASE chat_search`, classify, delete the docs row (outside the savepoint),
   log once per connection per class, and return. A new docs row gets its `doc_id` from
   `AUTOINCREMENT`; clear its range before the first insert anyway.
6. **`forget_chats`.** `DELETE FROM chat_search_fts WHERE rowid >= (d << 20) AND rowid < ((d +
   1) << 20)` for each doc selected by `SELECT doc_id FROM chat_search_docs WHERE session_id IN
   (SELECT id FROM chat_sessions WHERE <where_sql>)`, then delete those docs rows. One helper,
   called with the exact condition the path's chat statement uses. In `SQLiteAgentStore.delete`
   it goes after the proposals and fills deletes and before the chat delete, inside the existing
   transaction.
7. **`update`.** Keep the existence check. Extract before `write_transaction`. Inside it:
   `async with self.conn.execute("UPDATE …") as cur: changed = cur.rowcount`; call `index_chat`
   only when `changed == 1`.
8. **`search`.** Validate and normalize the query; quote as an FTS5 phrase with inner `"`
   doubled. Query `chat_search_fts` joined on `rowid >> 20 = chat_search_docs.doc_id` and
   `chat_search_docs.session_id = chat_sessions.id`, take the highest rowid per doc, then build
   snippets (FTS5 `snippet()` with empty markers or a Python cut on the stored text, whichever
   meets the 120-character rule; a probe showed `snippet()` with nToken 100 gives about 100
   characters around the match).
9. **Doctor gate.** A small `_probe_chat_search()` in `diagnostics.py` calling
   `chat_search_capable()` and `is_frozen()`, appended last to `gates`, with a comment in the
   style of the others. Risk to state in the agents.md section: a frozen build whose bundled
   SQLite is below 3.45 now fails `doctor` and so fails its packaging checks (intended).
10. **Tests.** Build databases from the session template (`tests/_schema_template.py`); never
    call `ensure_schema(`/`init_db(` directly in a new test file except where the migration
    test is allowlisted. Use the project's no-mock-library patterns (monkeypatch is fine).

## Edge Cases

- **A chat with more than 2^20 messages:** positions at or past 2^20 are not indexed; no error.
- **A message whose text is enormous (MBs):** indexed as one row; no truncation required, but
  extraction must not be quadratic.
- **Unicode the folding does not cover** (ø, ł): neither side folds; consistent, not an error.
- **`create` with a duplicate id** raises `IntegrityError` before indexing; nothing indexed.
- **Concurrent writers:** every index statement runs inside the caller's `write_transaction`;
  `_chat_search` never opens its own `write_transaction` (it is not re-entrant).
- **Tests that build databases on 3.40-like SQLite:** none on this host; the marker covers CI.
- **The per-connection off state** must not leak between tests (reset helper, or a fresh
  connection per test).

## Design Review

Developer (Sonnet), 2026-12-06: approve with changes. Applied: `ensure_index` never commits
(the write-lock source scan); the doctor gate-list pin and the Windows self-test count and
literal list; `windows_test_copy.py` left out deliberately; the guard allowlist corrected
(`_migrations_v48_v49.py` has no `chat_sessions` reference; `<module>` strings and
`ensure_schema` with a pinned count); the `/reset` path erases through the no-indexed-message
rule; the extraction rule pinned (marker messages indexed, positions compared with the
transcript); the full set of version pins; the snapshot tests to run; `where_sql` literal only;
ASCII detail without "skipped"; the physical test's control as its validity guard. Probed by
the reviewer on 3.45.1: `cur.rowcount` on an aiosqlite `UPDATE`, `in_transaction` across
savepoints, `snippet()`, rowid-range delete, the template copy carrying the FTS table and its
config.

## Citation Audit

Checked against `flight/02-search-and-filter` at `2fad9d53` (2026-12-06):
`ChatSessionRepository.create`/`update`/`delete`/`delete_all_for_agent`/`delete_older_than`/
`purge_messages` and `SQLiteAgentStore.delete` read in full (`repositories.py` around
3412-3590 and 446-478); `_write_lock.py::write_transaction` read in full; the v60 block at the
end of `ensure_schema`; `_probe_fts5` and `run_doctor`'s `gates` list (`diagnostics.py` around
609 and 1300-1364); `tests/test_doctor.py` `fts5: OK` pin and its no-`is_frozen` assertion;
`build.ps1` `Get-DoctorNeedles` (line 49) and the loop (line 365); `pyproject.toml` markers;
`tests/_schema_template.py` builds with `ensure_schema`; `connection.py::init_db` calls
`ensure_schema`; `SECURITY-MODEL.md` scrub statement at line 443. All present as cited.
